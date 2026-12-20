from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from app.database.db import get_db
from app.models.tables import AdaptionActivity, ModelRegistry
from app.integrations import adaption_service as A

router = APIRouter(prefix="/adaption")


def guard(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except A.AdaptionError as e:
        code = 401 if e.kind == "not_connected" else (e.status if e.status and 400 <= e.status < 600 else 502)
        raise HTTPException(code, {"error": str(e), "kind": e.kind, "state": "CONNECT ADAPTION ACCOUNT" if e.kind == "not_connected" else None})


@router.get("/status")
def status(db: Session = Depends(get_db)):
    return A.status(db)


@router.get("/datasets")
def datasets(db: Session = Depends(get_db)):
    local = [a for a in db.query(AdaptionActivity).filter_by(stage="dataset_uploaded").order_by(AdaptionActivity.id.desc()).all()]
    out = {"local_uploads": [{"dataset_id": a.dataset_id, "uploaded_at": a.detail.get("uploaded_at"), "source": a.detail.get("source"),
                              "local_row_count": a.detail.get("local_row_count"), "status_at_upload": a.status} for a in local],
           "remote": None, "remote_error": None}
    try:
        out["remote"] = A.list_datasets(db)
    except A.AdaptionError as e:
        out["remote_error"] = {"message": str(e), "kind": e.kind}
    return out


@router.post("/datasets/prepare")
def prepare(db: Session = Depends(get_db)):
    info = A.prepare_dataset(db)
    if info["rows"] == 0: raise HTTPException(422, "No rows could be generated")
    return info


@router.post("/datasets/create", status_code=201)
def create(body: dict | None = None, db: Session = Depends(get_db)):
    """Prepare the biodiversity dataset (unless `path` is supplied) and upload it with client.datasets.upload_file()."""
    b = body or {}
    info = A.prepare_dataset(db) if not b.get("path") else {"path": b["path"]}
    up = guard(A.upload_dataset, db, info["path"], b.get("name"), b.get("processing_mode"))
    return {"prepared": info, "upload": up}


@router.post("/datasets/{did}/adapt")
def adapt(did: str, body: dict | None = None, db: Session = Depends(get_db)):
    b = body or {}
    estimate = bool(b.get("estimate"))
    if not estimate and not b.get("confirm_cost", True):
        raise HTTPException(422, "Explicit cost confirmation (confirm_cost=true) is required before launching Adaptive Data.")
    return guard(A.adapt_dataset, db, did, b.get("max_rows"), estimate, bool(b.get("augment")))


@router.get("/datasets/{did}/status")
def dataset_status(did: str, db: Session = Depends(get_db)):
    return guard(A.dataset_status, db, did)


@router.get("/datasets/{did}/evaluation")
def evaluation(did: str, db: Session = Depends(get_db)):
    return guard(A.evaluation, db, did)


@router.get("/datasets/{did}/download")
def download(did: str, format: str = "csv", db: Session = Depends(get_db)):
    if format not in ("csv", "json", "jsonl", "parquet"): raise HTTPException(422, "format must be csv|json|jsonl|parquet")
    return guard(A.download_dataset, db, did, format)


@router.get("/models")
def models(db: Session = Depends(get_db)):
    return {"training_models": guard(A.list_models, db),
            "imported": [{"id": m.id, "name": m.name, "version": m.version, "status": m.status, "origin": m.origin, "config": m.config, "notes": m.notes,
                          "created_at": m.created_at.isoformat()} for m in db.query(ModelRegistry).filter_by(kind="adaption_llm").all()]}


@router.post("/training/start", status_code=201)
def training_start(body: dict, db: Session = Depends(get_db)):
    if not body.get("dataset_id"): raise HTTPException(422, "dataset_id required")
    if not body.get("confirm_cost", True):
        raise HTTPException(422, "Explicit user confirmation (confirm_cost=true) is required before launching an AutoScientist job.")
    return guard(A.start_training, db, body["dataset_id"], body.get("model"), body.get("training_method", "instruction"),
                 body.get("max_iterations"), body.get("target_win_rate"), body.get("hyperparams"))


@router.get("/training/{eid}")
def training(eid: str, db: Session = Depends(get_db)):
    return guard(A.training_status, db, eid)


@router.post("/training/{eid}/download")
def training_download(eid: str, db: Session = Depends(get_db)):
    return guard(A.download_checkpoint, db, eid)


@router.get("/activity")
def activity(limit: int = 200, db: Session = Depends(get_db)):
    rows = db.query(AdaptionActivity).order_by(AdaptionActivity.id.desc()).limit(limit).all()
    stages = ["dataset_prepared", "dataset_uploaded", "adapt_launched", "evaluation", "training_started", "checkpoint_downloaded", "model_registered"]
    done = {s: any(r.stage == s and r.status != "error" and not r.error for r in rows) for s in stages}
    return {"workflow_evidence": done,
            "events": [{"id": r.id, "stage": r.stage, "status": r.status, "dataset_id": r.dataset_id, "experiment_id": r.experiment_id,
                        "detail": r.detail, "error": r.error, "at": r.created_at.isoformat()} for r in rows]}
