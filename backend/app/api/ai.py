from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.db import get_db
from app.models.tables import Observation, TrainingJob
from app.api.common import obs_dict, run_job, job_dict, progress_cb
from app.services import pipeline
from app.ml.clustering.discovery import run_clustering

router = APIRouter(prefix="/ai")


def _analyze(db, audio, image, label, lat, lon, observed_at, habitat, license, source):
    if (lat is None) != (lon is None): raise HTTPException(422, "Provide both lat and lon")
    if lat is not None and pipeline.valid_coord(lat, lon)[0] is None: raise HTTPException(422, "Coordinates out of range")
    meta = dict(label=label, lat=lat, lon=lon, observed_at=observed_at, habitat=habitat, license=license, source=source)
    obs = pipeline.ingest(db, audio=audio, image=image, meta=meta)
    pipeline.classify(db, [obs.id]); db.refresh(obs)
    return obs_dict(obs, full=True, db=db)


@router.post("/analyze/audio", status_code=201)
def analyze_audio(audio: UploadFile = File(...), label: str | None = Form(None), lat: float | None = Form(None), lon: float | None = Form(None),
                  observed_at: str | None = Form(None), habitat: str | None = Form(None), license: str | None = Form(None),
                  source: str | None = Form(None), db: Session = Depends(get_db)):
    return _analyze(db, audio, None, label, lat, lon, observed_at, habitat, license, source)


@router.post("/analyze/image", status_code=201)
def analyze_image(image: UploadFile = File(...), label: str | None = Form(None), lat: float | None = Form(None), lon: float | None = Form(None),
                  observed_at: str | None = Form(None), habitat: str | None = Form(None), license: str | None = Form(None),
                  source: str | None = Form(None), db: Session = Depends(get_db)):
    return _analyze(db, None, image, label, lat, lon, observed_at, habitat, license, source)


@router.post("/analyze/multimodal", status_code=201)
def analyze_multimodal(audio: UploadFile | None = File(None), image: UploadFile | None = File(None), label: str | None = Form(None),
                       lat: float | None = Form(None), lon: float | None = Form(None), observed_at: str | None = Form(None),
                       habitat: str | None = Form(None), license: str | None = Form(None), source: str | None = Form(None),
                       db: Session = Depends(get_db)):
    return _analyze(db, audio, image, label, lat, lon, observed_at, habitat, license, source)


@router.post("/detect-unknown")
def detect_unknown(body: dict | None = None, db: Session = Depends(get_db)):
    """Re-run open-set scoring (optionally for given observation ids) against the current prototype library."""
    ids = (body or {}).get("observation_ids")
    n = pipeline.classify(db, ids)
    q = db.query(Observation).filter(Observation.status == "analyzed")
    if ids: q = q.filter(Observation.id.in_(ids))
    return {"rescored": n, "results": [obs_dict(o) for o in q.limit(500).all()]}


@router.post("/cluster", status_code=202)
def cluster(body: dict | None = None, db: Session = Depends(get_db)):
    b = body or {}
    def fn(s, job):
        return run_clustering(s, eps=b.get("eps"), min_samples=b.get("min_samples"), progress=progress_cb(s, job))
    return {"job_id": run_job("cluster", b, fn), "poll": "/api/training/jobs/{job_id}"}


@router.get("/results/{oid}")
def results(oid: int, db: Session = Depends(get_db)):
    o = db.get(Observation, oid)
    if not o: raise HTTPException(404, "Observation not found")
    return obs_dict(o, full=True, db=db)
