"""Shared helpers for API routes: serialisers, background job runner."""
import threading
import traceback
from datetime import datetime
from app.database.db import SessionLocal
from app.models.tables import Observation, TrainingJob, EcologicalMetadata


def obs_dict(o: Observation, full=False, db=None):
    d = {"id": o.id, "source": o.source, "source_id": o.source_id, "source_url": o.source_url, "license": o.license,
         "attribution": o.attribution, "is_demo": o.is_demo, "group_id": o.group_id, "label": o.label, "lat": o.lat, "lon": o.lon,
         "observed_at": o.observed_at.isoformat() if o.observed_at else None, "habitat": o.habitat, "status": o.status,
         "category": o.category, "predicted_species": o.predicted_species, "confidence": o.confidence,
         "novelty_score": o.novelty_score, "noise_type": o.noise_type, "modalities": o.modalities or [],
         "has_audio": bool(o.audio_path), "has_image": bool(o.image_path), "dataset_id": o.dataset_id,
         "error": o.error, "created_at": o.created_at.isoformat(),
         "quality_score": _q(o)}
    if full:
        a = dict(o.analysis or {})
        a.pop("spectrogram_png", None)
        d["analysis"] = a; d["quality"] = o.quality
        d["spectrogram_url"] = f"/api/files/spectrogram/{o.id}" if (o.analysis or {}).get("spectrogram_png") else None
        d["audio_url"] = f"/api/files/audio/{o.id}" if o.audio_path else None
        d["image_url"] = f"/api/files/image/{o.id}" if o.image_path else None
        if db is not None:
            em = db.query(EcologicalMetadata).filter_by(observation_id=o.id).first()
            d["weather"] = {"data": em.weather, "source": em.weather_source} if em else None
    return d


def _q(o):
    qs = [(o.quality or {}).get(k, {}).get("quality_score") for k in ("audio", "image")]
    qs = [q for q in qs if q is not None]
    return sum(qs) / len(qs) if qs else None


def job_dict(j: TrainingJob):
    return {"id": j.id, "kind": j.kind, "status": j.status, "progress": j.progress, "message": j.message, "config": j.config,
            "result": j.result, "model_id": j.model_id, "created_at": j.created_at.isoformat(),
            "finished_at": j.finished_at.isoformat() if j.finished_at else None}


def run_job(kind: str, config: dict, fn):
    """Run fn(db, job, progress) in a background thread with persisted progress. Failures are recorded, not hidden."""
    db = SessionLocal()
    job = TrainingJob(kind=kind, config=config, status="queued"); db.add(job); db.commit(); jid = job.id; db.close()

    def work():
        s = SessionLocal()
        j = s.get(TrainingJob, jid)
        try:
            j.status = "running"; s.commit()
            res = fn(s, j)
            j = s.get(TrainingJob, jid)
            if res is not None: j.result = {**(j.result or {}), **res}
            j.status, j.progress, j.finished_at = "completed", 1.0, datetime.utcnow(); s.commit()
        except Exception as e:  # noqa
            s.rollback(); j = s.get(TrainingJob, jid)
            j.status, j.message, j.finished_at = "failed", f"{type(e).__name__}: {e}", datetime.utcnow()
            j.result = {**(j.result or {}), "traceback": traceback.format_exc()[-1500:]}; s.commit()
        finally:
            s.close()
    threading.Thread(target=work, daemon=True).start()
    return jid


def progress_cb(db, job):
    def cb(p, m):
        job.progress, job.message = p, m; db.commit()
    return cb
