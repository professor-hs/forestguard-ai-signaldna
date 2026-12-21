"""Ingestion + analysis pipeline shared by all upload / analyze endpoints."""
import hashlib
import re
import uuid
from datetime import datetime
from pathlib import Path
from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.tables import Observation, Embedding, EcologicalMetadata
from app.ml.audio import features as audio_f
from app.ml.audio.noise_overlap import classify_noise, overlap_analysis
from app.ml.vision import features as image_f
from app.ml.open_set.novelty import build_libraries, decide


def safe_stem(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", Path(name).stem)[:60] or "file"


def save_upload(f: UploadFile, kind: str) -> dict:
    ext = Path(f.filename or "").suffix.lower()
    allowed = {"audio": settings.allowed_audio, "image": settings.allowed_image, "metadata": settings.allowed_meta}[kind]
    if ext not in allowed:
        raise HTTPException(415, f"Unsupported {kind} file type '{ext}'. Allowed: {sorted(allowed)}")
    dest_dir = settings.upload_dir / kind
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{uuid.uuid4().hex}{ext}"          # server-generated name; original kept in metadata only
    h, size, limit = hashlib.sha256(), 0, settings.max_upload_mb * 1024 * 1024
    with open(dest, "wb") as out:
        while chunk := f.file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                out.close(); dest.unlink(missing_ok=True)
                raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB limit")
            h.update(chunk); out.write(chunk)
    if size == 0:
        dest.unlink(missing_ok=True); raise HTTPException(400, "Empty file")
    return {"path": str(dest), "sha256": h.hexdigest(), "size": size, "original_name": f.filename}


def parse_date(v):
    if not v: return None
    if isinstance(v, datetime): return v
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y"):
        try: return datetime.strptime(str(v)[:19] if "T" in str(v) or " " in str(v) else str(v)[:10], fmt)
        except ValueError: continue
    try: return datetime.fromisoformat(str(v).replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError: return None


def valid_coord(lat, lon):
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None, None
    return (lat, lon) if -90 <= lat <= 90 and -180 <= lon <= 180 else (None, None)


def standardise_species(name):
    if not name: return None
    n = re.sub(r"\s+", " ", str(name).strip())
    if not n: return None
    parts = n.split(" ")
    return " ".join([parts[0].capitalize()] + [p.lower() for p in parts[1:]])  # Genus species


def _store_embedding(db, obs_id, modality, res):
    db.query(Embedding).filter_by(observation_id=obs_id, modality=modality).delete()
    db.add(Embedding(observation_id=obs_id, modality=modality, vector=res["vector"],
                     backbone=res["config"]["backbone"], config=res["config"], model_version=res["config"]["backbone"]))


def extract_features(db: Session, obs: Observation):
    """Feature extraction for whichever modalities exist. Failures are recorded, never hidden."""
    obs.analysis = dict(obs.analysis or {}); obs.quality = dict(obs.quality or {})
    mods, errors = [], []
    if obs.audio_path:
        try:
            res = audio_f.extract(obs.audio_path, settings.upload_dir / "derived", f"obs{obs.id}")
            _store_embedding(db, obs.id, "audio", res)
            obs.quality["audio"] = res["quality"]
            noise = classify_noise(res["logmel"], res["power_spec"], res["descriptors"])
            obs.analysis.update(audio_descriptors=res["descriptors"], noise=noise, overlap=overlap_analysis(res["logmel"]),
                                waveform_env=res["waveform_env"], spectrogram_png=res["spectrogram_png"])
            mods.append("audio")
        except audio_f.InvalidAudio as e:
            errors.append(f"audio: {e}")
    if obs.image_path:
        try:
            res = image_f.extract(obs.image_path)
            _store_embedding(db, obs.id, "image", res)
            obs.quality["image"] = res["quality"]
            mods.append("image")
        except image_f.InvalidImage as e:
            errors.append(f"image: {e}")
    obs.modalities = mods
    obs.error = "; ".join(errors) or None
    obs.status = "analyzed" if (mods or (obs.lat is not None)) and not (errors and not mods) else "failed"
    if not obs.audio_path and not obs.image_path:
        obs.status = "analyzed"  # metadata-only observation
    db.flush()
    return obs


def classify(db: Session, ids=None):
    """Open-set classification of analysed observations against the current prototype library + ecological plausibility."""
    from app.ml.fusion.plausibility import assess_plausibility
    libs = build_libraries(db)
    q = db.query(Observation).filter(Observation.status == "analyzed")
    if ids: q = q.filter(Observation.id.in_(ids))
    n = 0
    for o in q.all():
        noise = (o.analysis or {}).get("noise")
        d = decide(o, libs, noise)
        o.category, o.novelty_score, o.confidence = d["category"], d.get("novelty"), d.get("confidence")
        o.predicted_species = d.get("species") if d["category"] in ("known", "ambiguous") else None
        o.noise_type = d.get("noise_type")
        plaus = assess_plausibility(db, o, o.predicted_species)
        o.analysis = {**(o.analysis or {}), "decision": d, "ecological_plausibility": plaus,
                      "libraries": {m: {"classes": l.classes, "tau": l.tau, "calibration": l.calibration} for m, l in libs.items()}}
        n += 1
    db.commit()
    return n


def attach_weather(db: Session, obs: Observation):
    if obs.lat is None or obs.lon is None or not obs.observed_at: return None
    from app.integrations.weather import get_weather
    w = get_weather(db, obs.lat, obs.lon, obs.observed_at)
    if w.get("available"):
        db.query(EcologicalMetadata).filter_by(observation_id=obs.id).delete()
        db.add(EcologicalMetadata(observation_id=obs.id, weather=w["data"], weather_source=w["source_url"]))
        db.commit()
    return w


def ingest(db: Session, *, audio: UploadFile | None, image: UploadFile | None, meta: dict, dataset_id=None) -> Observation:
    if not audio and not image and meta.get("lat") is None:
        raise HTTPException(400, "Provide at least one of audio, image, or coordinates/metadata")
    lat, lon = valid_coord(meta.get("lat"), meta.get("lon")) if meta.get("lat") not in (None, "") else (None, None)
    obs = Observation(dataset_id=dataset_id, source=meta.get("source") or "user-upload", license=meta.get("license") or "unspecified",
                      label=standardise_species(meta.get("label")), lat=lat, lon=lon, observed_at=parse_date(meta.get("observed_at")),
                      habitat=meta.get("habitat"), is_demo=bool(meta.get("is_demo")), source_url=meta.get("source_url"),
                      attribution=meta.get("attribution"), source_id=meta.get("source_id"),
                      group_id=meta.get("group_id") or uuid.uuid4().hex[:12], status="pending")
    stored = {}
    if audio: stored["audio"] = save_upload(audio, "audio"); obs.audio_path = stored["audio"]["path"]
    if image: stored["image"] = save_upload(image, "image"); obs.image_path = stored["image"]["path"]
    obs.analysis = {"uploads": {k: {"original_name": v["original_name"], "sha256": v["sha256"], "size": v["size"]} for k, v in stored.items()}}
    db.add(obs); db.flush()
    extract_features(db, obs)
    db.commit()
    return obs
