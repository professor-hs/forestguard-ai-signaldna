"""Open-set recognition: per-modality embedding spaces, class prototypes, calibrated thresholds, novelty scores.

Threshold selection procedure (documented, data-driven):
  1. Standardise embeddings (z-score using all stored vectors of that modality), L2-normalise -> cosine geometry.
  2. Class prototype = normalised mean of labelled samples of a species.
  3. For every labelled sample, compute leave-one-out similarity to its own-class prototype (own) and to every
     other-class prototype (other).
  4. If both own and other sets exist: tau = threshold maximising Youden's J (TPR-FPR) between own and other.
     Else if >=5 own LOO values: tau = 5th percentile of own similarities. Else: tau = DEFAULT_TAU and the library
     is flagged 'uncalibrated'.
  Novelty = logistic((tau - best_similarity)/0.05)  -> 0.5 exactly at the threshold.
"""
import math
from collections import defaultdict
import numpy as np
from sqlalchemy.orm import Session
from app.models.tables import Embedding, Observation

DEFAULT_TAU = 0.5
MIN_PER_CLASS = 2


def _l2(a):
    n = np.linalg.norm(a, axis=-1, keepdims=True)
    return a / np.maximum(n, 1e-9)


class Space:
    """Embedding space for one modality."""

    def __init__(self, modality: str):
        self.modality = modality
        self.ids: list[int] = []
        self.index: dict[int, int] = {}
        self.mean = None
        self.std = None
        self.X = np.zeros((0, 0))

    @classmethod
    def load(cls, db: Session, modality: str):
        sp = cls(modality)
        rows = db.query(Embedding).filter(Embedding.modality == modality).order_by(Embedding.id).all()
        latest = {}
        for r in rows:
            latest[r.observation_id] = r.vector
        if not latest:
            return sp
        from collections import Counter
        dim = Counter(len(v) for v in latest.values()).most_common(1)[0][0]   # ignore vectors from a different backbone
        latest = {k: v for k, v in latest.items() if len(v) == dim}
        sp.ids = list(latest.keys())
        raw = np.array([latest[i] for i in sp.ids], dtype=float)
        sp.mean = raw.mean(0)
        sp.std = raw.std(0)
        sp.std[sp.std < 1e-9] = 1.0
        if len(sp.ids) < 3:      # too few samples to standardise sensibly
            sp.mean = np.zeros(raw.shape[1]); sp.std = np.maximum(np.abs(raw).mean(0), 1e-6)
        sp.X = _l2((raw - sp.mean) / sp.std)
        sp.index = {oid: k for k, oid in enumerate(sp.ids)}
        return sp

    def vec(self, oid):
        k = self.index.get(oid)
        return None if k is None else self.X[k]


class Library:
    """Prototype library for one modality, built from labelled observations."""

    def __init__(self, space: Space, labels: dict[int, str]):
        self.space = space
        self.by_class = defaultdict(list)
        for oid, lab in labels.items():
            if oid in space.index:
                self.by_class[lab].append(oid)
        self.sums = {c: space.X[[space.index[o] for o in ids]].sum(0) for c, ids in self.by_class.items()}
        self.counts = {c: len(ids) for c, ids in self.by_class.items()}
        self.classes = sorted(c for c, n in self.counts.items() if n >= MIN_PER_CLASS)
        self.tau, self.calibration = self._calibrate()

    def proto(self, c, exclude=None):
        s, n = self.sums[c], self.counts[c]
        if exclude is not None and exclude in self.by_class[c]:
            s = s - self.space.vec(exclude); n -= 1
        if n < 1: return None
        return _l2(s / n)

    def sims(self, v, exclude=None):
        out = {}
        for c in self.classes:
            p = self.proto(c, exclude)
            if p is not None and (exclude is None or self.counts[c] - (exclude in self.by_class[c]) >= 1):
                out[c] = float(v @ p)
        return out

    def _calibrate(self):
        own, other = [], []
        for c, ids in self.by_class.items():
            if c not in self.classes: continue
            for oid in ids:
                s = self.sims(self.space.vec(oid), exclude=oid)
                if c in s: own.append(s[c])
                other += [v for k, v in s.items() if k != c]
        info = {"n_own": len(own), "n_other": len(other), "n_classes": len(self.classes)}
        if len(own) >= 3 and len(other) >= 3:
            cand = np.unique(np.concatenate([own, other]))
            best, tau = -1, DEFAULT_TAU
            for t in cand:
                j = np.mean(np.array(own) >= t) - np.mean(np.array(other) >= t)
                if j > best: best, tau = j, float(t)
            tau = max(tau, 0.15)  # never accept negative/near-zero cosine similarity as a known match
            info.update(method="youden_J_loo", youden_j=float(best), status="calibrated", floor_applied=(tau == 0.15))
            return tau, info
        if len(own) >= 5:
            info.update(method="p5_own_class_loo", status="calibrated")
            return float(np.percentile(own, 5)), info
        info.update(method="default", status="uncalibrated",
                    warning="Too few labelled samples to calibrate; default threshold in use.")
        return DEFAULT_TAU, info

    def score(self, oid: int):
        """Open-set scoring for an observation in this space."""
        v = self.space.vec(oid)
        if v is None: return None
        if not self.classes:
            return {"available": False, "reason": "no species with >=%d labelled samples in this modality" % MIN_PER_CLASS}
        s = self.sims(v, exclude=oid)
        if not s:
            return {"available": False, "reason": "no usable reference prototypes"}
        order = sorted(s.items(), key=lambda kv: -kv[1])
        best, s1 = order[0]
        s2 = order[1][1] if len(order) > 1 else None
        novelty = 1 / (1 + math.exp((s1 - self.tau) / 0.05))
        z = np.array(list(s.values())) / 0.1
        p = np.exp(z - z.max()); p /= p.sum()
        conf = float(p[list(s.keys()).index(best)])
        return {"available": True, "species": best, "similarity": s1, "second_similarity": s2,
                "margin": None if s2 is None else s1 - s2, "novelty": float(novelty), "confidence": conf,
                "tau": self.tau, "calibration": self.calibration["status"], "top": order[:3]}


def build_libraries(db: Session):
    labels = {o.id: o.label for o in db.query(Observation).filter(Observation.label.isnot(None)).all()}
    libs = {}
    for m in ("audio", "image"):
        sp = Space.load(db, m)
        libs[m] = Library(sp, labels)
    return libs


MODALITY_WEIGHT = {"audio": 1.0, "image": 1.0}


def decide(obs: Observation, libs: dict, noise: dict | None) -> dict:
    """Fuse modality scores (late fusion) into a four-way decision. Missing modalities are ignored, never negative."""
    parts, used, missing = {}, [], []
    for m in ("audio", "image"):
        has = (m == "audio" and obs.audio_path) or (m == "image" and obs.image_path)
        if not has:
            missing.append(m); continue
        r = libs[m].score(obs.id)
        if r is None: missing.append(m); continue
        parts[m] = r
        if r.get("available"): used.append(m)
    q = obs.quality or {}
    qual = {"audio": (q.get("audio") or {}).get("quality_score", 1.0), "image": (q.get("image") or {}).get("quality_score", 1.0)}
    out = {"modalities_used": used, "modalities_missing": missing, "per_modality": parts,
           "noise": noise, "quality": qual}

    strong_audio_match = bool(parts.get("audio", {}).get("available") and parts["audio"].get("novelty", 1.0) < 0.25)
    if (
        "image" not in used
        and not strong_audio_match
        and noise
        and noise["verdict"] not in ("biological", "unresolved", "insects")
        and noise["scores"][noise["verdict"]] >= 0.35
        and noise["scores"]["biological"] < noise["scores"][noise["verdict"]]
    ):
        out.update(category="noise", noise_type=noise["verdict"], novelty=None, species=None, confidence=None,
                   reason=f"Dominant non-biological spectral signature ({noise['verdict']}, score "
                          f"{noise['scores'][noise['verdict']]:.2f} > biological {noise['scores']['biological']:.2f}).")
        return out
    if not used:
        why = "; ".join(f"{m}: {p.get('reason')}" for m, p in parts.items() if not p.get("available")) or "no modality with embeddings"
        out.update(category="unclassified", noise_type=None, novelty=None, species=None, confidence=None,
                   reason="Cannot compare with known species - " + why + ". Missing evidence is not treated as novelty.")
        return out
    w = {m: MODALITY_WEIGHT[m] * (0.5 + 0.5 * qual[m]) for m in used}
    tw = sum(w.values())
    nov = sum(parts[m]["novelty"] * w[m] for m in used) / tw
    conf = sum(parts[m]["confidence"] * w[m] for m in used) / tw
    votes = defaultdict(float)
    for m in used:
        if parts[m]["novelty"] <= 0.55: votes[parts[m]["species"]] += w[m]
    species = max(votes, key=votes.get) if votes else parts[used[0]]["species"]
    disagree = len({parts[m]["species"] for m in used if parts[m]["novelty"] <= 0.55}) > 1
    small_margin = any((parts[m]["margin"] is not None and parts[m]["margin"] < 0.03) for m in used)
    poor = min(qual[m] for m in used) < 0.3
    out.update(novelty=float(nov), confidence=float(conf), species=species, noise_type=None,
               contributions={m: w[m] / tw for m in used})
    if nov >= 0.65 and not poor:
        out.update(category="unfamiliar", reason="Similarity to every known species prototype is below the calibrated "
                   f"threshold in all available modalities ({', '.join(used)}); fused novelty {nov:.2f}.", species=None)
    elif nov < 0.35 and not disagree and not small_margin:
        out.update(category="known", reason=f"Matches the {species} prototype above the calibrated threshold with adequate margin.")
    else:
        bits = []
        if disagree: bits.append("modalities disagree on species")
        if small_margin: bits.append("top-two species similarity margin is small")
        if poor: bits.append("poor evidence quality")
        if 0.35 <= nov < 0.65: bits.append(f"intermediate novelty {nov:.2f}")
        out.update(category="ambiguous", reason="Ambiguous: " + ", ".join(bits or ["borderline evidence"]) + ".")
    return out
