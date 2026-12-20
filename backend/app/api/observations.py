from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.db import get_db
from app.models.tables import (Observation, Dataset, UnknownCluster, ModelRegistry, TrainingJob, Embedding, EcologicalMetadata,
                               DatasetFile, ClusterMember)
from app.api.common import obs_dict
from app.services import pipeline

router = APIRouter()


@router.get("/health")
def health():
    return {"status": "ok", "time": datetime.utcnow().isoformat()}


@router.get("/system/status")
def system_status(db: Session = Depends(get_db)):
    import importlib.metadata as md
    def v(p):
        try: return md.version(p)
        except Exception: return None
    return {"app": settings.app_name, "database": settings.database_url.split("///")[-1] if "sqlite" in settings.database_url else "postgres",
            "counts": {"observations": db.query(Observation).count(), "datasets": db.query(Dataset).count(),
                       "embeddings": db.query(Embedding).count(), "models": db.query(ModelRegistry).count(),
                       "active_clusters": db.query(UnknownCluster).filter_by(status="active").count()},
            "libraries": {p: v(p) for p in ("torch", "librosa", "scikit-learn", "opencv-python-headless", "adaption", "fastapi", "umap-learn")},
            "image_backbone": __import__("os").getenv("IMAGE_BACKBONE", "handcrafted"),
            "keys_configured": {"ADAPTION_API_KEY": bool(settings.adaption_api_key), "XENO_CANTO_API_KEY": bool(settings.xeno_canto_api_key)},
            "priority_weights": settings.priority_weights}


def _mask_coord(val: float | None, mask: bool):
    if val is None or not mask:
        return val
    return round(val, 1)  # ~11 km grid obfuscation to protect sensitive wildlife locations


@router.get("/dashboard")
def dashboard(mask_coords: bool | None = None, db: Session = Depends(get_db)):
    do_mask = settings.mask_sensitive_coords if mask_coords is None else mask_coords
    obs = db.query(Observation).all()
    analysed = [o for o in obs if o.status == "analyzed"]
    cats = Counter(o.category or "unclassified" for o in analysed)
    trend = defaultdict(int)
    for o in obs: trend[(o.observed_at or o.created_at).strftime("%Y-%m")] += 1
    seen, div = set(), []
    for o in sorted([o for o in obs if o.label], key=lambda o: o.observed_at or o.created_at):
        seen.add(o.label); div.append({"period": (o.observed_at or o.created_at).strftime("%Y-%m"), "species": len(seen)})
    div_t = {}
    for d in div: div_t[d["period"]] = d["species"]
    conf = Counter(min(int((o.confidence or 0) * 10), 9) for o in analysed if o.confidence is not None)
    clusters = db.query(UnknownCluster).filter_by(status="active").all()
    sizes = Counter(c.size for c in clusters)
    noise = Counter((o.noise_type or ("biological/other" if (o.analysis or {}).get("noise") else None)) for o in analysed if o.audio_path)
    noise.pop(None, None)
    models = db.query(ModelRegistry).order_by(ModelRegistry.id.desc()).all()
    latest = {}
    for m in models: latest.setdefault(m.kind, m)
    return {
        "cards": {"total_observations": len(obs), "known": cats.get("known", 0),
                  "unknown_signatures": cats.get("unfamiliar", 0), "active_clusters": len(clusters),
                  "audio_analysed": sum(1 for o in analysed if o.audio_path and "audio" in (o.modalities or [])),
                  "images_analysed": sum(1 for o in analysed if o.image_path and "image" in (o.modalities or [])),
                  "pending_investigations": sum(1 for c in clusters if c.investigation_status == "pending"),
                  "demo_observations": sum(1 for o in obs if o.is_demo),
                  "model_status": {k: {"id": m.id, "version": m.version, "status": m.status, "origin": m.origin} for k, m in latest.items()}},
        "categories": dict(cats),
        "observation_trend": [{"period": k, "count": v} for k, v in sorted(trend.items())],
        "acoustic_categories": [{"name": k, "count": v} for k, v in noise.items()],
        "cluster_size_distribution": [{"size": k, "clusters": v} for k, v in sorted(sizes.items())],
        "confidence_distribution": [{"bin": f"{i / 10:.1f}-{(i + 1) / 10:.1f}", "count": conf.get(i, 0)} for i in range(10)],
        "diversity_trend": [{"period": k, "species": v} for k, v in sorted(div_t.items())],
        "geo": [{"id": o.id, "lat": _mask_coord(o.lat, do_mask), "lon": _mask_coord(o.lon, do_mask), "coords_masked": do_mask, "category": o.category, "label": o.label or o.predicted_species, "is_demo": o.is_demo}
                for o in obs if o.lat is not None],
    }


@router.get("/observations")
def list_observations(q: str | None = None, category: str | None = None, source: str | None = None, demo: bool | None = None,
                      modality: str | None = None, sort: str = "created_at", order: str = "desc",
                      page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200), db: Session = Depends(get_db)):
    qs = db.query(Observation)
    if q: qs = qs.filter((Observation.label.ilike(f"%{q}%")) | (Observation.predicted_species.ilike(f"%{q}%")) | (Observation.habitat.ilike(f"%{q}%")))
    if category: qs = qs.filter(Observation.category == category)
    if source: qs = qs.filter(Observation.source == source)
    if demo is not None: qs = qs.filter(Observation.is_demo == demo)
    if modality == "audio": qs = qs.filter(Observation.audio_path.isnot(None))
    if modality == "image": qs = qs.filter(Observation.image_path.isnot(None))
    col = getattr(Observation, sort, None)
    if col is None: raise HTTPException(400, f"Cannot sort by '{sort}'")
    qs = qs.order_by(col.desc() if order == "desc" else col.asc())
    total = qs.count()
    items = qs.offset((page - 1) * page_size).limit(page_size).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [obs_dict(o) for o in items]}


@router.post("/observations/upload", status_code=201)
def upload_observation(audio: UploadFile | None = File(None), image: UploadFile | None = File(None),
                       label: str | None = Form(None), lat: float | None = Form(None), lon: float | None = Form(None),
                       observed_at: str | None = Form(None), habitat: str | None = Form(None), license: str | None = Form(None),
                       source: str | None = Form(None), source_url: str | None = Form(None), attribution: str | None = Form(None),
                       group_id: str | None = Form(None), fetch_weather: bool = Form(False), dataset_id: int | None = Form(None),
                       db: Session = Depends(get_db)):
    meta = dict(label=label, lat=lat, lon=lon, observed_at=observed_at, habitat=habitat, license=license, source=source,
                source_url=source_url, attribution=attribution, group_id=group_id)
    if (lat is None) != (lon is None): raise HTTPException(422, "Provide both lat and lon")
    if lat is not None and pipeline.valid_coord(lat, lon)[0] is None: raise HTTPException(422, "Coordinates out of range")
    obs = pipeline.ingest(db, audio=audio, image=image, meta=meta, dataset_id=dataset_id)
    pipeline.classify(db, [obs.id])
    w = pipeline.attach_weather(db, obs) if fetch_weather else None
    db.refresh(obs)
    return {"observation": obs_dict(obs, full=True, db=db), "weather_status": None if w is None else {"available": w["available"], "error": w.get("error")}}


@router.get("/observations/{oid}")
def get_observation(oid: int, db: Session = Depends(get_db)):
    o = db.get(Observation, oid)
    if not o: raise HTTPException(404, "Observation not found")
    return obs_dict(o, full=True, db=db)


@router.patch("/observations/{oid}/label")
def set_label(oid: int, body: dict, db: Session = Depends(get_db)):
    o = db.get(Observation, oid)
    if not o: raise HTTPException(404, "Observation not found")
    o.label = pipeline.standardise_species(body.get("label")); db.commit()
    return obs_dict(o)


@router.delete("/observations/{oid}")
def delete_observation(oid: int, db: Session = Depends(get_db)):
    o = db.get(Observation, oid)
    if not o: raise HTTPException(404, "Observation not found")
    for p in (o.audio_path, o.image_path, (o.analysis or {}).get("spectrogram_png")):
        if p: Path(p).unlink(missing_ok=True)
    db.query(Embedding).filter_by(observation_id=oid).delete()
    db.query(EcologicalMetadata).filter_by(observation_id=oid).delete()
    db.query(ClusterMember).filter_by(observation_id=oid).delete()
    db.query(DatasetFile).filter_by(observation_id=oid).update({"observation_id": None})
    db.delete(o); db.commit()
    return {"deleted": oid}


@router.get("/files/{kind}/{oid}")
def get_file(kind: str, oid: int, db: Session = Depends(get_db)):
    o = db.get(Observation, oid)
    if not o: raise HTTPException(404, "Observation not found")
    p = {"audio": o.audio_path, "image": o.image_path, "spectrogram": (o.analysis or {}).get("spectrogram_png")}.get(kind)
    if not p or not Path(p).exists(): raise HTTPException(404, f"No {kind} file")
    return FileResponse(p)
