"""Autonomous pattern discovery: modality-aware cosine distance + DBSCAN, 2D projection, scoring, dossiers."""
import math
from datetime import datetime
import numpy as np
from sklearn.cluster import DBSCAN
from sklearn.decomposition import PCA
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.tables import (Observation, UnknownCluster, ClusterMember, DiscoveryDossier, EcologicalMetadata)
from app.ml.open_set.novelty import Space, build_libraries

POOL = ("unfamiliar", "unclassified")


def sat(n, k):
    return 1 - math.exp(-max(n, 0) / k)


def fused_distance(obs, spaces):
    """Pairwise cosine distance averaged over modalities shared by both observations.
    Pairs with no shared modality get distance 1.0 (no evidence of similarity), never 0."""
    n = len(obs)
    num, den = np.zeros((n, n)), np.zeros((n, n))
    for m, sp in spaces.items():
        has = np.array([sp.vec(o.id) is not None and getattr(o, f"{m}_path") is not None for o in obs])
        if has.sum() < 1: continue
        X = np.zeros((n, sp.X.shape[1]))
        for i, o in enumerate(obs):
            if has[i]: X[i] = sp.vec(o.id)
        D = 1 - X @ X.T
        mask = np.outer(has, has).astype(float)
        num += D * mask; den += mask
    dist = np.where(den > 0, num / np.maximum(den, 1), 1.0)
    np.fill_diagonal(dist, 0.0)
    return np.clip((dist + dist.T) / 2, 0, 2), den


def project_2d(obs, spaces):
    blocks = []
    for m, sp in spaces.items():
        if sp.X.size == 0: continue
        B = np.zeros((len(obs), sp.X.shape[1]))
        for i, o in enumerate(obs):
            v = sp.vec(o.id)
            if v is not None: B[i] = v
        blocks.append(B)
    if not blocks or len(obs) < 2:
        return np.zeros((len(obs), 2)), "none"
    X = np.hstack(blocks)
    if len(obs) >= 15:
        try:
            import umap
            return umap.UMAP(n_components=2, metric="cosine", n_neighbors=min(15, len(obs) - 1), random_state=7).fit_transform(X), "umap"
        except Exception:
            pass
    Z = PCA(n_components=2, random_state=7).fit_transform(X) if X.shape[1] >= 2 else np.zeros((len(obs), 2))
    return Z, "pca"


def run_clustering(db: Session, eps=None, min_samples=None, progress=None):
    eps = eps or settings.dbscan_eps
    min_samples = min_samples or settings.dbscan_min_samples
    progress = progress or (lambda p, m: None)
    progress(0.05, "Loading candidate observations")
    pool = db.query(Observation).filter(Observation.category.in_(POOL), Observation.status == "analyzed").all()
    spaces = {"audio": Space.load(db, "audio"), "image": Space.load(db, "image")}
    prev = {c.id: {m.observation_id for m in db.query(ClusterMember).filter_by(cluster_id=c.id)}
            for c in db.query(UnknownCluster).filter_by(status="active")}
    result = {"pool_size": len(pool), "eps": eps, "min_samples": min_samples, "clusters": 0, "noise_points": 0, "projection": None}
    if len(pool) < max(min_samples, 2):
        _dissolve_all(db); db.commit()
        result["message"] = "Not enough unfamiliar observations to cluster."
        return result
    progress(0.25, "Computing fused cosine distances")
    D, shared = fused_distance(pool, spaces)
    progress(0.5, "DBSCAN clustering")
    labels = DBSCAN(eps=eps, min_samples=min_samples, metric="precomputed").fit_predict(D)
    progress(0.65, "Projecting to 2D")
    xy, proj = project_2d(pool, spaces)
    result["projection"] = proj
    result["noise_points"] = int((labels == -1).sum())

    groups = {}
    for i, l in enumerate(labels):
        if l >= 0: groups.setdefault(int(l), []).append(i)
    # preserve identifiers by maximum member overlap with previous clusters
    last = max([int(c.code.split("-")[1]) for c in db.query(UnknownCluster).all()] + [0])
    codes, used_prev = {}, set()
    for g, idx in groups.items():
        ids = {pool[i].id for i in idx}
        best = max(prev.items(), key=lambda kv: len(kv[1] & ids), default=None)
        if best and best[0] not in used_prev and len(best[1] & ids) / max(len(ids), 1) >= 0.5:
            codes[g] = best[0]; used_prev.add(best[0])
    for cid in prev:
        if cid not in used_prev:
            c = db.get(UnknownCluster, cid); c.status = "dissolved"
    for m in db.query(ClusterMember).all(): db.delete(m)
    db.flush()

    libs = build_libraries(db)
    for g, idx in groups.items():
        progress(0.7 + 0.25 * (g + 1) / max(len(groups), 1), f"Building dossier {g + 1}/{len(groups)}")
        if g in codes:
            cl = db.get(UnknownCluster, codes[g]); cl.status = "active"
        else:
            last += 1
            cl = UnknownCluster(code=f"UNKNOWN-{last:03d}"); db.add(cl); db.flush()
        members = [pool[i] for i in idx]
        sub = D[np.ix_(idx, idx)]
        k = len(idx)
        avg_sim = float(1 - sub[np.triu_indices(k, 1)].mean()) if k > 1 else 1.0
        stats = _cluster_stats(db, members, avg_sim, spaces, libs)
        cl.size, cl.stats, cl.priority, cl.updated_at = k, stats, stats["priority"]["score"], datetime.utcnow()
        cl.centroid_2d = [float(xy[idx, 0].mean()), float(xy[idx, 1].mean())]
        for j, i in enumerate(idx):
            cen_sim = float(1 - np.mean(D[i, idx]))
            db.add(ClusterMember(cluster_id=cl.id, observation_id=pool[i].id, x=float(xy[i, 0]), y=float(xy[i, 1]),
                                 similarity_to_centroid=cen_sim))
        db.flush()
        build_dossier(db, cl, members, stats)
    # unclustered pool points keep coordinates for the explorer (cluster_id = None) via result
    result["clusters"] = len(groups)
    result["unclustered"] = [{"observation_id": pool[i].id, "x": float(xy[i, 0]), "y": float(xy[i, 1])}
                             for i in range(len(pool)) if labels[i] == -1]
    db.commit()
    progress(1.0, "Done")
    return result


def _dissolve_all(db):
    for c in db.query(UnknownCluster).filter_by(status="active"): c.status = "dissolved"
    for m in db.query(ClusterMember).all(): db.delete(m)


def _cluster_stats(db, members, avg_sim, spaces, libs):
    n = len(members)
    groups = {o.group_id or f"obs-{o.id}" for o in members}
    locs = {(round(o.lat, 2), round(o.lon, 2)) for o in members if o.lat is not None and o.lon is not None}
    dates = [o.observed_at for o in members if o.observed_at]
    span_days = (max(dates) - min(dates)).days if len(dates) > 1 else 0
    novs = [o.novelty_score for o in members if o.novelty_score is not None]
    quals = []
    for o in members:
        qs = [(o.quality or {}).get(k, {}).get("quality_score") for k in ("audio", "image")]
        qs = [q for q in qs if q is not None]
        if qs: quals.append(float(np.mean(qs)))
    mods = [len(o.modalities or []) for o in members]
    novelty = float(np.mean(novs)) if novs else None
    recurrence = None
    if len(groups) >= 2:
        recurrence = 0.5 * sat(len(groups) - 1, 3) + 0.25 * sat(len(locs) - 1, 2) + 0.25 * sat(span_days, 30)
    elif len(groups) == 1:
        recurrence = 0.0
    reliability = 0.4 * (np.mean(quals) if quals else 0.3) + 0.3 * max(avg_sim, 0) + 0.2 * (np.mean(mods) / 2 if mods else 0) + 0.1 * sat(n - 1, 4)
    w = settings.priority_weights
    comps = {"novelty": novelty, "recurrence": recurrence, "reliability": float(reliability)}
    avail = {k: v for k, v in comps.items() if v is not None}
    score = sum(w[k] * v for k, v in avail.items()) / max(sum(w[k] for k in avail), 1e-9)
    desc_keys = ["spectral_centroid_hz", "spectral_bandwidth_hz", "median_pitch_hz", "onset_rate_per_s", "spectral_flatness", "active_frame_ratio"]
    acoustic = {}
    for k in desc_keys:
        vals = [((o.analysis or {}).get("audio_descriptors") or {}).get(k) for o in members]
        vals = [v for v in vals if v is not None]
        if vals: acoustic[k] = {"mean": float(np.mean(vals)), "std": float(np.std(vals)), "n": len(vals)}
    visual = {}
    for k in ("blur_laplacian_var", "brightness", "obstruction_score"):
        vals = [((o.quality or {}).get("image") or {}).get(k) for o in members]
        vals = [v for v in vals if v is not None]
        if vals: visual[k] = {"mean": float(np.mean(vals)), "std": float(np.std(vals)), "n": len(vals)}
    # similarity of cluster centroid to known species prototypes, per modality
    known_sim = {}
    for m, lib in libs.items():
        sp = lib.space
        vs = [sp.vec(o.id) for o in members if sp.vec(o.id) is not None]
        if not vs or not lib.classes: continue
        c = np.mean(vs, 0); c /= max(np.linalg.norm(c), 1e-9)
        sims = sorted(((cl, float(c @ lib.proto(cl))) for cl in lib.classes), key=lambda kv: -kv[1])[:5]
        known_sim[m] = {"nearest": sims, "tau": lib.tau, "calibration": lib.calibration["status"]}
    return {"n_observations": n, "distinct_recordings": len(groups), "n_locations": len(locs),
            "first_observed": min(dates).isoformat() if dates else None, "last_observed": max(dates).isoformat() if dates else None,
            "span_days": span_days, "avg_similarity": avg_sim, "acoustic": acoustic, "visual": visual,
            "known_similarity": known_sim, "demo_data_members": sum(1 for o in members if o.is_demo),
            "modality_counts": {"audio": sum(1 for o in members if o.audio_path), "image": sum(1 for o in members if o.image_path)},
            "priority": {"score": float(score), "components": comps, "weights": w,
                         "formula": "Priority = (w_n*novelty + w_r*recurrence + w_l*reliability) / sum(weights of available terms)"}}


def build_dossier(db, cl, members, stats):
    p = stats["priority"]["components"]
    missing = []
    if not stats["modality_counts"]["audio"]: missing.append("No audio evidence in this cluster")
    if not stats["modality_counts"]["image"]: missing.append("No image evidence in this cluster")
    if stats["distinct_recordings"] < 3: missing.append("Fewer than 3 independent recordings (recurrence weakly established)")
    if stats["n_locations"] < 2: missing.append("Single (or unknown) location - spatial recurrence not established")
    if not stats["known_similarity"]: missing.append("No reference library available - similarity to known species cannot be computed")
    if not any(o.observed_at for o in members): missing.append("No observation dates")
    if not any(o.lat is not None for o in members): missing.append("No coordinates")
    if any(o.is_demo for o in members): missing.append("Contains DEMO/public-sample data - not a real field discovery")
    unc = []
    if p["novelty"] is not None and p["novelty"] < 0.75: unc.append("Novelty is moderate; observations may be unusual variants of known species.")
    if stats["distinct_recordings"] < 3: unc.append("Few independent recordings; cluster could reflect a single source or recording artefact.")
    if any("calibration" in v and v["calibration"] == "uncalibrated" for v in stats["known_similarity"].values()):
        unc.append("Open-set threshold is uncalibrated (too few labelled reference samples).")
    unc.append("Embeddings are handcrafted/baseline features; similarity does not prove taxonomic distinctness.")
    recs = ["Collect additional independent recordings/photos at the same and neighbouring sites.",
            "Have a taxonomic specialist review the audio spectrograms and images below.",
            "Compare against regional reference libraries (Xeno-canto, iNaturalist, GBIF) not in the current reference set."]
    if stats["n_locations"] < 2: recs.append("Survey additional locations to test spatial recurrence.")
    if stats["modality_counts"]["image"] == 0: recs.append("Obtain photographic or camera-trap evidence.")
    if stats["modality_counts"]["audio"] == 0: recs.append("Obtain acoustic recordings.")
    weather = []
    for o in members:
        em = db.query(EcologicalMetadata).filter_by(observation_id=o.id).first()
        if em and em.weather: weather.append({"observation_id": o.id, "weather": em.weather, "source": em.weather_source})
    habitats = sorted({o.habitat for o in members if o.habitat})
    evidence = [{"observation_id": o.id, "audio_url": f"/api/files/audio/{o.id}" if o.audio_path else None,
                 "image_url": f"/api/files/image/{o.id}" if o.image_path else None,
                 "spectrogram_url": f"/api/files/spectrogram/{o.id}" if (o.analysis or {}).get("spectrogram_png") else None,
                 "source": o.source, "source_url": o.source_url, "license": o.license, "is_demo": o.is_demo,
                 "lat": o.lat, "lon": o.lon, "observed_at": o.observed_at.isoformat() if o.observed_at else None,
                 "novelty": o.novelty_score} for o in members]
    content = {
        "1_identifier": cl.code,
        "disclaimer": "Unconfirmed pattern candidate. NOT a scientifically verified new species.",
        "2_observation_count": stats["n_observations"],
        "3_audio_evidence": [e for e in evidence if e["audio_url"]],
        "4_image_evidence": [e for e in evidence if e["image_url"]],
        "5_acoustic_fingerprint": stats["acoustic"],
        "6_visual_fingerprint": stats["visual"],
        "7_environmental_context": {"habitats": habitats, "weather_records": weather[:20],
                                    "note": "Weather is context only and does not indicate identity."},
        "8_similarity_to_known_species": stats["known_similarity"],
        "9_novelty_score": p["novelty"], "10_recurrence_score": p["recurrence"], "11_reliability_score": p["reliability"],
        "priority": stats["priority"],
        "12_uncertainty": unc,
        "13_visualisation": {"endpoint": f"/api/discoveries/{cl.id}", "centroid_2d": cl.centroid_2d},
        "14_missing_evidence": missing,
        "15_recommended_investigation": recs,
        "cluster_stats": {k: stats[k] for k in ("distinct_recordings", "n_locations", "first_observed", "last_observed", "avg_similarity", "span_days")},
        "evidence": evidence,
        "generated_at": datetime.utcnow().isoformat(),
    }
    d = db.query(DiscoveryDossier).filter_by(cluster_id=cl.id).first()
    if d: d.content, d.generated_at = content, datetime.utcnow()
    else: db.add(DiscoveryDossier(cluster_id=cl.id, content=content))
    return content
