from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.database.db import get_db
from app.models.tables import ModelRegistry, ModelMetric, TrainingJob, Observation, AuditLog
from app.api.common import run_job, job_dict, progress_cb
from app.ml.training.train import train_classifier, incremental_update, evaluate_library
from app.services import pipeline
from app.ml.clustering.discovery import run_clustering

router = APIRouter()


def _start(kind, cfg):
    def fn(s, job):
        train_classifier(s, job, kind, cfg)
    return {"job_id": run_job(f"train_{kind}", cfg, fn)}


@router.post("/training/audio", status_code=202)
def train_audio(cfg: dict | None = None):
    return _start("audio", cfg or {})


@router.post("/training/image", status_code=202)
def train_image(cfg: dict | None = None):
    return _start("image", cfg or {})


@router.get("/training/jobs")
def jobs(db: Session = Depends(get_db)):
    return [job_dict(j) for j in db.query(TrainingJob).order_by(TrainingJob.id.desc()).limit(100).all()]


@router.get("/training/jobs/{jid}")
def job(jid: int, db: Session = Depends(get_db)):
    j = db.get(TrainingJob, jid)
    if not j: raise HTTPException(404, "Job not found")
    return job_dict(j)


def model_dict(m):
    return {"id": m.id, "name": m.name, "kind": m.kind, "version": m.version, "parent_id": m.parent_id, "classes": m.classes,
            "config": m.config, "status": m.status, "origin": m.origin, "is_active": bool(m.is_active),
            "approved_by": m.approved_by, "approved_at": m.approved_at.isoformat() if m.approved_at else None,
            "artifact_sha256": m.artifact_sha256, "notes": m.notes, "created_at": m.created_at.isoformat(),
            "has_artifact": bool(m.path and Path(m.path).exists())}


@router.post("/models/{mid}/approve")
def approve_model(mid: int, body: dict, db: Session = Depends(get_db)):
    """Require explicit human approval before activating a model version."""
    m = db.get(ModelRegistry, mid)
    if not m:
        raise HTTPException(404, "Model not found")
    approver = (body.get("approved_by") or "").strip()
    if not approver:
        raise HTTPException(422, "approved_by is required for human model activation.")
    db.query(ModelRegistry).filter_by(kind=m.kind).update({"is_active": False})
    m.is_active = True
    m.approved_by = approver
    m.approved_at = datetime.utcnow()
    db.add(AuditLog(actor=approver, action="model_approved_activated", target_type="model_registry", target_id=str(mid),
                    details={"kind": m.kind, "version": m.version}))
    db.commit()
    return model_dict(m)


@router.post("/models/{mid}/rollback")
def rollback_model(mid: int, body: dict | None = None, db: Session = Depends(get_db)):
    """Roll back to a model's parent version."""
    m = db.get(ModelRegistry, mid)
    if not m or not m.parent_id:
        raise HTTPException(404, "No parent version available for rollback")
    parent = db.get(ModelRegistry, m.parent_id)
    if not parent:
        raise HTTPException(404, "Parent model not found")
    actor = ((body or {}).get("actor") or "operator").strip()
    db.query(ModelRegistry).filter_by(kind=m.kind).update({"is_active": False})
    parent.is_active = True
    db.add(AuditLog(actor=actor, action="model_rollback", target_type="model_registry", target_id=str(parent.id),
                    details={"from_version": m.version, "to_version": parent.version, "kind": m.kind}))
    db.commit()
    return model_dict(parent)


@router.get("/models")
def models(db: Session = Depends(get_db)):
    return [model_dict(m) for m in db.query(ModelRegistry).order_by(ModelRegistry.id.desc()).all()]


@router.get("/models/{mid}/metrics")
def metrics(mid: int, db: Session = Depends(get_db)):
    m = db.get(ModelRegistry, mid)
    if not m: raise HTTPException(404, "Model not found")
    return {"model": model_dict(m), "metrics": [{"split": x.split, "metrics": x.metrics, "confusion_matrix": x.confusion_matrix}
                                                 for x in db.query(ModelMetric).filter_by(model_id=mid).all()]}


@router.get("/models/{mid}/download")
def download(mid: int, db: Session = Depends(get_db)):
    m = db.get(ModelRegistry, mid)
    if not m or not m.path or not Path(m.path).exists(): raise HTTPException(404, "No downloadable artifact for this model")
    return FileResponse(m.path, filename=Path(m.path).name)


@router.get("/learning/status")
def learning_status(db: Session = Depends(get_db)):
    return {"current_library_evaluation": evaluate_library(db),
            "versions": [model_dict(m) for m in db.query(ModelRegistry).filter_by(kind="prototype_library").order_by(ModelRegistry.version.desc()).all()]}


@router.post("/learning/update")
def learning_update(body: dict, db: Session = Depends(get_db)):
    """body: {"labels": {"<observation_id>": "Genus species", ...}} - newly VERIFIED labels."""
    labels = {int(k): pipeline.standardise_species(v) for k, v in (body.get("labels") or {}).items() if v}
    if not labels: raise HTTPException(422, "Provide labels: {observation_id: species}")
    missing = [i for i in labels if not db.get(Observation, i)]
    if missing: raise HTTPException(404, f"Unknown observation ids: {missing}")
    res = incremental_update(db, list(labels), labels)
    pipeline.classify(db)
    cl = run_clustering(db)
    return {**res, "reclassified": True, "clusters_after": cl.get("clusters")}
