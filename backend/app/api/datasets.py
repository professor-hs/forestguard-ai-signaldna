import csv
import io
import json
from collections import Counter
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, BackgroundTasks
from fastapi.responses import Response
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.db import get_db
from app.models.tables import Dataset, DatasetFile, Observation
from app.services import pipeline
from app.ml.training.train import group_split
from app.api.common import obs_dict

router = APIRouter(prefix="/datasets")


def ds_dict(d, db):
    files = db.query(DatasetFile).filter_by(dataset_id=d.id).all()
    return {"id": d.id, "name": d.name, "source": d.source, "license": d.license, "status": d.status, "is_demo": d.is_demo,
            "created_at": d.created_at.isoformat(), "n_files": len(files), "n_duplicates": sum(f.is_duplicate for f in files),
            "n_observations": db.query(Observation).filter_by(dataset_id=d.id).count(), "report": d.report}


@router.get("")
def list_datasets(db: Session = Depends(get_db)):
    return [ds_dict(d, db) for d in db.query(Dataset).order_by(Dataset.id.desc()).all()]


def _read_meta(f: UploadFile):
    raw = f.file.read(settings.max_upload_mb * 1024 * 1024).decode("utf-8-sig", errors="replace")
    ext = Path(f.filename or "").suffix.lower()
    try:
        rows = json.loads(raw) if ext == ".json" else list(csv.DictReader(io.StringIO(raw)))
    except Exception as e:
        raise HTTPException(422, f"Cannot parse metadata file: {e}")
    if isinstance(rows, dict): rows = rows.get("records") or rows.get("rows") or [rows]
    if not isinstance(rows, list): raise HTTPException(422, "Metadata must be a list of records")
    out = {}
    for r in rows:
        fn = (r.get("filename") or r.get("file") or "").strip()
        if fn: out[Path(fn).stem.lower()] = r
    return out, len(rows)


@router.post("/upload", status_code=201)
def upload_dataset(files: list[UploadFile] = File(...), metadata: UploadFile | None = File(None), name: str = Form("Untitled dataset"),
                   source: str = Form("user-upload"), license: str = Form("unspecified"), is_demo: bool = Form(False),
                   dataset_id: int | None = Form(None), db: Session = Depends(get_db)):
    ds = db.get(Dataset, dataset_id) if dataset_id else None
    if dataset_id and not ds: raise HTTPException(404, "Dataset not found")
    if not ds:
        ds = Dataset(name=name, source=source, license=license, is_demo=is_demo); db.add(ds); db.flush()
    meta, n_meta = ({}, 0)
    if metadata: meta, n_meta = _read_meta(metadata)
    groups: dict[str, dict] = {}
    rejected = []
    for f in files:
        ext = Path(f.filename or "").suffix.lower()
        kind = "audio" if ext in settings.allowed_audio else "image" if ext in settings.allowed_image else None
        if not kind:
            rejected.append({"file": f.filename, "reason": f"unsupported type '{ext}'"}); continue
        try:
            st = pipeline.save_upload(f, kind)
        except HTTPException as e:
            rejected.append({"file": f.filename, "reason": e.detail}); continue
        dup = db.query(DatasetFile).filter_by(sha256=st["sha256"]).first() is not None
        rec = DatasetFile(dataset_id=ds.id, original_name=f.filename, stored_path=st["path"], kind=kind, sha256=st["sha256"],
                          size_bytes=st["size"], is_duplicate=dup, license=license, source=source)
        db.add(rec)
        if dup:
            continue  # exact duplicate: file retained for audit, excluded from observations
        g = groups.setdefault(pipeline.safe_stem(f.filename).lower(), {"rec": {}, "stem": Path(f.filename).stem.lower()})
        g["rec"][kind] = (rec, st)
    db.flush()
    created = []
    for key, g in groups.items():
        m = meta.get(g["stem"], {})
        lat, lon = pipeline.valid_coord(m.get("lat") or m.get("latitude"), m.get("lon") or m.get("longitude"))
        obs = Observation(dataset_id=ds.id, source=m.get("source") or source, license=m.get("license") or license,
                          label=pipeline.standardise_species(m.get("species") or m.get("label")), lat=lat, lon=lon,
                          observed_at=pipeline.parse_date(m.get("observed_at") or m.get("date")), habitat=m.get("habitat"),
                          is_demo=is_demo, group_id=m.get("group_id") or g["stem"], status="pending",
                          audio_path=g["rec"]["audio"][1]["path"] if "audio" in g["rec"] else None,
                          image_path=g["rec"]["image"][1]["path"] if "image" in g["rec"] else None,
                          analysis={"uploads": {k: {"original_name": v[1]["original_name"], "sha256": v[1]["sha256"]} for k, v in g["rec"].items()}})
        db.add(obs); db.flush()
        for rec, _ in g["rec"].values(): rec.observation_id = obs.id
        created.append(obs.id)
    ds.status = "created"; db.commit()
    return {"dataset": ds_dict(ds, db), "observations_created": len(created), "metadata_rows": n_meta, "rejected": rejected,
            "metadata_matched": sum(1 for g in groups.values() if g["stem"] in meta)}


@router.get("/{did}")
def get_dataset(did: int, db: Session = Depends(get_db)):
    d = db.get(Dataset, did)
    if not d: raise HTTPException(404, "Dataset not found")
    files = db.query(DatasetFile).filter_by(dataset_id=did).all()
    return {**ds_dict(d, db), "files": [{"id": f.id, "name": f.original_name, "kind": f.kind, "size": f.size_bytes, "duplicate": f.is_duplicate,
                                          "license": f.license, "source": f.source, "observation_id": f.observation_id, "sha256": f.sha256[:16]} for f in files[:500]]}


def _preprocess(did: int):
    from app.database.db import SessionLocal
    db = SessionLocal()
    try:
        d = db.get(Dataset, did); d.status = "preprocessing"; db.commit()
        obs = db.query(Observation).filter_by(dataset_id=did).all()
        invalid, done = [], 0
        for o in obs:
            if o.status in ("pending", "failed"):
                pipeline.extract_features(db, o)
                if o.status == "failed": invalid.append({"observation_id": o.id, "error": o.error})
                done += 1
        db.commit()
        pipeline.classify(db, [o.id for o in obs])
        d.report = _report(db, did, invalid, done); d.status = "ready"; db.commit()
    except Exception as e:  # noqa
        db.rollback(); d = db.get(Dataset, did); d.status = "failed"; d.report = {"error": f"{type(e).__name__}: {e}"}; db.commit()
    finally:
        db.close()


def _report(db, did, invalid, processed):
    st = _stats(db, did)
    return {"processed_now": processed, "invalid_removed": invalid, **st,
            "pipeline": {"audio": "mono, 16 kHz, silent/empty rejected, clipping & SNR flags, log-Mel/MFCC features (originals preserved)",
                         "image": "validated, 224px resize, blur/brightness/obstruction flags, exact-duplicate removal at upload, embedding",
                         "metadata": "dates & coordinates validated, species names standardised, missing values preserved (never invented)",
                         "split": "group-aware by recording/observation group (no leakage)"}}


def _stats(db, did):
    obs = db.query(Observation).filter_by(dataset_id=did).all()
    files = db.query(DatasetFile).filter_by(dataset_id=did).all()
    lab = [(o.id, o.label, o.group_id or str(o.id)) for o in obs if o.label]
    split = group_split(lab) if len({l[1] for l in lab}) >= 1 and lab else {}
    leak = None
    if split:
        g = {k: {(o[2]) for o in lab if o[0] in v} for k, v in split.items()}
        leak = len(g["train"] & g["test"]) + len(g["train"] & g["val"]) + len(g["val"] & g["test"])
    qi = Counter(i for o in obs for k in ("audio", "image") for i in ((o.quality or {}).get(k) or {}).get("issues", []))
    return {"n_observations": len(obs), "n_files": len(files), "duplicates": sum(f.is_duplicate for f in files),
            "class_distribution": dict(Counter(o.label for o in obs if o.label)),
            "modalities": {"audio": sum(1 for o in obs if o.audio_path), "image": sum(1 for o in obs if o.image_path),
                           "both": sum(1 for o in obs if o.audio_path and o.image_path)},
            "status_counts": dict(Counter(o.status for o in obs)),
            "missing_metadata": {"label": sum(1 for o in obs if not o.label), "coordinates": sum(1 for o in obs if o.lat is None),
                                 "date": sum(1 for o in obs if not o.observed_at), "habitat": sum(1 for o in obs if not o.habitat),
                                 "license": sum(1 for o in obs if o.license in (None, "", "unspecified"))},
            "quality_issues": dict(qi), "licenses": dict(Counter(o.license for o in obs)), "sources": dict(Counter(o.source for o in obs)),
            "split_preview": {k: len(v) for k, v in split.items()}, "split_group_leakage": leak}


@router.post("/{did}/preprocess", status_code=202)
def preprocess(did: int, bg: BackgroundTasks, db: Session = Depends(get_db)):
    if not db.get(Dataset, did): raise HTTPException(404, "Dataset not found")
    bg.add_task(_preprocess, did)
    return {"accepted": True, "dataset_id": did, "message": "Preprocessing started; poll GET /api/datasets/{id}"}


@router.get("/{did}/statistics")
def statistics(did: int, db: Session = Depends(get_db)):
    if not db.get(Dataset, did): raise HTTPException(404, "Dataset not found")
    return _stats(db, did)


@router.get("/{did}/export")
def export(did: int, format: str = "csv", db: Session = Depends(get_db)):
    d = db.get(Dataset, did)
    if not d: raise HTTPException(404, "Dataset not found")
    rows = [obs_dict(o) for o in db.query(Observation).filter_by(dataset_id=did).all()]
    cols = ["id", "label", "category", "predicted_species", "novelty_score", "lat", "lon", "observed_at", "habitat", "source", "license", "is_demo", "group_id", "modalities", "status"]
    if format == "json":
        return Response(json.dumps({"dataset": d.name, "source": d.source, "license": d.license, "records": rows}, default=str, indent=1),
                        media_type="application/json", headers={"Content-Disposition": f"attachment; filename=dataset_{did}.json"})
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore"); w.writeheader()
    for r in rows: w.writerow({**r, "modalities": "|".join(r["modalities"])})
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename=dataset_{did}.csv"})
