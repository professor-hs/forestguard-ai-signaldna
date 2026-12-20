"""Supervised training on stored embeddings + leakage-safe (group-aware) splitting + incremental prototype updates."""
from collections import defaultdict
from datetime import datetime
import random
import numpy as np
import joblib
from sklearn.neural_network import MLPClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score, precision_recall_fscore_support, confusion_matrix
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.tables import (Observation, Embedding, ModelRegistry, ModelMetric, TrainingJob)
from app.ml.open_set.novelty import Space, Library

MIN_TOTAL_WARN = 60


def group_split(samples, seed=7, frac=(0.7, 0.15, 0.15)):
    """samples: list of (obs_id, label, group_id). Splits by GROUP so one recording/observation group never
    straddles train/val/test (prevents leakage). Stratified by class where possible."""
    rng = random.Random(seed)
    by_class = defaultdict(lambda: defaultdict(list))
    for oid, lab, g in samples: by_class[lab][g].append(oid)
    split = {"train": [], "val": [], "test": []}
    for lab, groups in by_class.items():
        gs = list(groups); rng.shuffle(gs); n = len(gs)
        if n >= 3:
            n_test = max(1, round(n * frac[2])); n_val = max(1, round(n * frac[1]))
        elif n == 2:
            n_test, n_val = 1, 0
        else:
            n_test = n_val = 0
        for i, g in enumerate(gs):
            s = "test" if i < n_test else "val" if i < n_test + n_val else "train"
            split[s] += groups[g]
    return split


def train_classifier(db: Session, job: TrainingJob, kind: str, cfg: dict):
    modality = "audio" if kind == "audio" else "image"
    def prog(p, m):
        job.progress, job.message = p, m; db.commit()
    prog(0.05, "Collecting labelled samples")
    rows = (db.query(Observation, Embedding).join(Embedding, Embedding.observation_id == Observation.id)
            .filter(Embedding.modality == modality, Observation.label.isnot(None), Observation.status == "analyzed").all())
    latest = {o.id: (o, e) for o, e in rows}
    samples = [(o.id, o.label, o.group_id or f"obs{o.id}") for o, _ in latest.values()]
    classes = sorted({s[1] for s in samples})
    if len(classes) < 2:
        raise ValueError(f"Need >=2 labelled species with {modality} embeddings; found {len(classes)}.")
    prog(0.15, "Group-aware train/val/test split")
    split = group_split(samples, seed=cfg.get("seed", 7))
    if not split["train"] or not split["test"]:
        raise ValueError("Not enough independent groups per class for a held-out test set (need >=2 groups/class).")
    X = {k: np.array([latest[i][1].vector for i in ids]) for k, ids in split.items() if ids}
    y = {k: np.array([latest[i][0].label for i in ids]) for k, ids in split.items() if ids}
    scaler = StandardScaler().fit(X["train"])
    Xt, yt = scaler.transform(X["train"]), y["train"]
    if cfg.get("augment", True):           # feature-space augmentation (gaussian jitter) on TRAIN only
        rng = np.random.default_rng(cfg.get("seed", 7))
        k = int(cfg.get("augment_copies", 2))
        Xt = np.vstack([Xt] + [Xt + rng.normal(0, 0.05, Xt.shape) for _ in range(k)]); yt = np.concatenate([yt] * (k + 1))
    prog(0.35, "Training model")
    algo = cfg.get("algorithm", "mlp")
    model = (MLPClassifier(hidden_layer_sizes=tuple(cfg.get("hidden", [128, 64])), max_iter=int(cfg.get("epochs", 300)),
                           early_stopping=False, random_state=cfg.get("seed", 7)) if algo == "mlp"
             else LogisticRegression(max_iter=1000))
    model.fit(Xt, yt)
    prog(0.8, "Evaluating on held-out test split")
    result = {}
    for s in ("val", "test"):
        if s not in X: continue
        pred = model.predict(scaler.transform(X[s]))
        p, r, f, _ = precision_recall_fscore_support(y[s], pred, average="macro", zero_division=0)
        cm = confusion_matrix(y[s], pred, labels=classes)
        result[s] = {"accuracy": float(accuracy_score(y[s], pred)), "precision_macro": float(p), "recall_macro": float(r),
                     "f1_macro": float(f), "n": int(len(y[s])), "confusion_matrix": cm.tolist(), "labels": classes}
    last = db.query(ModelRegistry).filter_by(kind=f"{kind}_classifier").order_by(ModelRegistry.version.desc()).first()
    version = (last.version + 1) if last else 1
    path = settings.model_dir / f"{kind}_classifier_v{version}.joblib"
    joblib.dump({"scaler": scaler, "model": model, "classes": classes, "config": cfg, "modality": modality}, path)
    warn = []
    if len(samples) < MIN_TOTAL_WARN:
        warn.append(f"Only {len(samples)} labelled samples - model is NOT trained with sufficient real data; treat metrics as indicative only.")
    m = ModelRegistry(name=f"{kind}-{algo}", kind=f"{kind}_classifier", version=version, parent_id=last.id if last else None,
                      path=str(path), classes=classes, status="trained", origin="local",
                      config={**cfg, "algorithm": algo, "split_sizes": {k: len(v) for k, v in split.items()}, "warnings": warn,
                              "split_strategy": "group-aware (recording/observation group) stratified by class"})
    db.add(m); db.flush()
    for s, r in result.items():
        db.add(ModelMetric(model_id=m.id, split=s, metrics={k: v for k, v in r.items() if k not in ("confusion_matrix", "labels")},
                           confusion_matrix={"matrix": r["confusion_matrix"], "labels": r["labels"]}))
    job.model_id = m.id
    job.result = {"model_id": m.id, "version": version, "test": result.get("test"), "warnings": warn}
    db.commit()


def evaluate_library(db: Session):
    """Leave-one-out prototype-library evaluation per modality (used to compare before/after incremental updates)."""
    labels = {o.id: o.label for o in db.query(Observation).filter(Observation.label.isnot(None), Observation.status == "analyzed")}
    out = {}
    for m in ("audio", "image"):
        sp = Space.load(db, m)
        lib = Library(sp, labels)
        ok = tot = 0
        for oid, lab in labels.items():
            if oid not in sp.index: continue
            s = lib.sims(sp.vec(oid), exclude=oid)
            if not s: continue
            tot += 1; ok += int(max(s, key=s.get) == lab)
        out[m] = {"classes": lib.classes, "n_eval": tot, "loo_accuracy": (ok / tot) if tot else None,
                  "tau": lib.tau, "calibration": lib.calibration["status"]}
    return out


def incremental_update(db: Session, new_ids: list[int], labels: dict[int, str]):
    """Add newly VERIFIED labels; library is rebuilt from the full replay set (all earlier labelled embeddings are
    retained, so earlier species are not forgotten). Previous version preserved; before/after metrics compared."""
    prev_labels = {i: db.get(Observation, i).label for i in new_ids}
    for i in new_ids: db.get(Observation, i).label = None
    db.commit()
    before = evaluate_library(db)
    for i in new_ids: db.get(Observation, i).label = labels[i]
    db.commit()
    after = evaluate_library(db)
    last = db.query(ModelRegistry).filter_by(kind="prototype_library").order_by(ModelRegistry.version.desc()).first()
    reg = ModelRegistry(name="prototype-library", kind="prototype_library", version=(last.version + 1) if last else 1,
                        parent_id=last.id if last else None, status="trained", origin="local",
                        classes=sorted({r[0] for r in db.query(Observation.label).filter(Observation.label.isnot(None)).all()}),
                        config={"strategy": "prototype update with full replay buffer (all labelled embeddings retained)",
                                "added_observation_ids": new_ids, "before": before, "after": after,
                                "previous_labels_of_added": prev_labels, "updated_at": datetime.utcnow().isoformat()})
    db.add(reg); db.commit()
    return {"model_id": reg.id, "version": reg.version, "before": before, "after": after}
