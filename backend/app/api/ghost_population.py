"""API routes for Mission 02 — The Ghost Population (offline-first)."""
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session
from app.database.db import get_db
from app.models.tables import GhostRun, GhostSite, GhostSpecies, GhostPrediction, GhostVerificationPlan
from app.ml.ghost.ingest import ingest_ghost_dataset, extract_files_from_zip
from app.ml.ghost.occupancy import train_and_predict
from app.ml.ghost.analysis import species_trends, regional_trends, observation_bias_summary
from app.ml.ghost.optimizer import optimize_field_verification, compute_site_priorities

router = APIRouter(prefix="/ghost-population")


def _latest_run(db: Session, run_id: int | None = None) -> GhostRun:
    r = db.get(GhostRun, run_id) if run_id else db.query(GhostRun).order_by(GhostRun.id.desc()).first()
    if not r:
        raise HTTPException(404, "No Ghost Population dataset has been ingested yet.")
    return r


@router.post("/ingest", status_code=201)
def ingest(
    zip_file: UploadFile | None = File(None),
    files: list[UploadFile] | None = File(None),
    source_label: str = Form("uploaded"),
    db: Session = Depends(get_db),
):
    raw_map: dict[str, bytes] = {}
    if zip_file is not None:
        raw_map.update(extract_files_from_zip(zip_file.file.read()))
    if files:
        for f in files:
            name = Path(f.filename or "").name.lower()
            if name.endswith(".zip"):
                raw_map.update(extract_files_from_zip(f.file.read()))
            elif name.endswith(".csv"):
                raw_map[name] = f.file.read()
    if not raw_map:
        raise HTTPException(422, "Upload the supplementary dataset ZIP or the 6 required CSV files.")
    try:
        return ingest_ghost_dataset(db, raw_map, source_label=source_label)
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.post("/train")
def train(body: dict | None = None, db: Session = Depends(get_db)):
    b = body or {}
    try:
        res = train_and_predict(db, run_id=b.get("run_id"))
        plan = optimize_field_verification(
            db, res["run_id"],
            budget_limit=float(b.get("budget_limit", 30.0)),
            min_per_region=int(b.get("min_per_region", 2)),
        )
        return {**res, "field_verification": plan}
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get("/overview")
def overview(db: Session = Depends(get_db)):
    r = db.query(GhostRun).order_by(GhostRun.id.desc()).first()
    if not r:
        return {"ingested": False, "status": "not_ingested", "message": "Upload the Mission 02 dataset ZIP or 6 CSV files to begin."}
    plan = db.query(GhostVerificationPlan).filter_by(run_id=r.id).order_by(GhostVerificationPlan.id.desc()).first()
    return {
        "ingested": True, "run_id": r.id, "dataset_version": r.dataset_version, "model_version": r.model_version,
        "status": r.status, "counts": r.counts, "cal_blind_split": r.cal_blind_split,
        "data_quality_summary": {
            "missing_values": (r.data_quality_report or {}).get("missing_values", 0),
            "duplicate_records": (r.data_quality_report or {}).get("duplicate_records", 0),
            "invalid_records": (r.data_quality_report or {}).get("invalid_records", 0),
            "corrected_fields": (r.data_quality_report or {}).get("corrected_fields", 0),
            "zero_active_minute_surveys": (r.data_quality_report or {}).get("zero_active_minute_surveys", 0),
        },
        "model_trained": r.status == "trained",
        "has_verification_plan": plan is not None,
        "created_at": r.created_at.isoformat(),
    }


@router.get("/data-quality")
def data_quality(db: Session = Depends(get_db)):
    r = _latest_run(db)
    return {"run_id": r.id, "dataset_version": r.dataset_version, "report": r.data_quality_report, "cal_blind_split": r.cal_blind_split, "provenance": r.provenance}


@router.get("/occupancy")
def occupancy(
    region: str | None = None, species_id: str | None = None, wave: str | None = None,
    split: str | None = None, trend_category: str | None = None,
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    r = _latest_run(db)
    sites = {s.site_id: s for s in db.query(GhostSite).all()}
    q = db.query(GhostPrediction).filter_by(run_id=r.id)
    if species_id: q = q.filter_by(species_id=species_id.upper())
    if wave: q = q.filter_by(wave=wave.upper())
    if split: q = q.filter_by(split=split.upper())
    if trend_category: q = q.filter_by(trend_category=trend_category)
    if region:
        reg_sites = [sid for sid, st in sites.items() if st.region == region.upper()]
        q = q.filter(GhostPrediction.site_id.in_(reg_sites))
    total = q.count()
    rows = q.order_by(GhostPrediction.priority_score.desc(), GhostPrediction.site_id).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total, "page": page, "page_size": page_size,
        "items": [{
            "site_id": p.site_id, "region": sites[p.site_id].region if p.site_id in sites else None,
            "species_id": p.species_id, "wave": p.wave, "split": p.split,
            "raw_detection_rate": p.raw_detection_rate, "estimated_occupancy": p.estimated_occupancy,
            "detection_prob": p.detection_prob, "ci_low": p.ci_low, "ci_high": p.ci_high,
            "uncertainty": p.uncertainty, "confidence_category": p.confidence_category,
            "effective_effort": p.effective_effort, "observation_coverage": p.observation_coverage,
            "n_surveys": p.n_surveys, "trend_category": p.trend_category,
            "explanation": p.explanation, "warnings": p.warnings or [], "priority_score": p.priority_score,
        } for p in rows],
    }


@router.get("/sites-summary")
def sites_summary(db: Session = Depends(get_db)):
    r = _latest_run(db)
    rows = compute_site_priorities(db, r.id)
    sites = {s.site_id: s for s in db.query(GhostSite).all()}
    has_coords = any(s.lat is not None and s.lon is not None for s in sites.values())
    enriched = [{**row, "lat": sites[row["site_id"]].lat, "lon": sites[row["site_id"]].lon} for row in rows]
    return {
        "has_coordinates": has_coords,
        "note": "Real geographic coordinates present." if has_coords else "No GPS coordinates in sites.csv; showing schematic regional distribution without fabricating map coordinates.",
        "items": enriched,
    }


@router.get("/species-trends")
def get_species_trends(db: Session = Depends(get_db)):
    r = _latest_run(db)
    return {"run_id": r.id, "items": species_trends(db, r.id)}


@router.get("/regional-trends")
def get_regional_trends(db: Session = Depends(get_db)):
    r = _latest_run(db)
    return {"run_id": r.id, "items": regional_trends(db, r.id)}


@router.get("/observation-bias")
def get_observation_bias(db: Session = Depends(get_db)):
    r = _latest_run(db)
    return {"run_id": r.id, **observation_bias_summary(db, r.id)}


@router.get("/field-verification")
def get_field_verification(db: Session = Depends(get_db)):
    r = _latest_run(db)
    plan = db.query(GhostVerificationPlan).filter_by(run_id=r.id).order_by(GhostVerificationPlan.id.desc()).first()
    if not plan:
        return {"run_id": r.id, "feasible": None, "selected_sites": [], "message": "Train the model or run optimisation to generate a plan."}
    reg_counts = {}
    for s in plan.selected_sites or []:
        reg_counts[s["region"]] = reg_counts.get(s["region"], 0) + 1
    return {
        "plan_id": plan.id, "run_id": r.id, "feasible": plan.feasible, "message": plan.message,
        "budget_limit": plan.budget_limit, "min_per_region": plan.min_per_region,
        "total_cost": plan.total_cost, "remaining_budget": plan.remaining_budget,
        "regional_counts": reg_counts, "selected_sites": plan.selected_sites,
        "manual_overrides": plan.manual_overrides, "created_at": plan.created_at.isoformat(),
    }


@router.post("/field-verification/optimize")
def reoptimize(body: dict | None = None, db: Session = Depends(get_db)):
    b = body or {}
    r = _latest_run(db, b.get("run_id"))
    budget = float(b.get("budget_limit", 30.0))
    min_reg = int(b.get("min_per_region", 2))
    if budget <= 0 or min_reg < 0:
        raise HTTPException(422, "budget_limit must be > 0 and min_per_region >= 0")
    return optimize_field_verification(
        db, r.id, budget_limit=budget, min_per_region=min_reg,
        weights=b.get("weights"),
        manual_include=b.get("manual_include"),
        manual_exclude=b.get("manual_exclude"),
        actor=b.get("actor") or "scientific_user",
    )


@router.get("/blind-predictions")
def blind_predictions(
    region: str | None = None, species_id: str | None = None, wave: str | None = None,
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Independent predictions on BLIND sites ONLY. Reference occupancy is never stored or returned for BLIND sites."""
    r = _latest_run(db)
    sites = {s.site_id: s for s in db.query(GhostSite).filter_by(split="BLIND").all()}
    q = db.query(GhostPrediction).filter_by(run_id=r.id, split="BLIND")
    if species_id: q = q.filter_by(species_id=species_id.upper())
    if wave: q = q.filter_by(wave=wave.upper())
    if region:
        q = q.filter(GhostPrediction.site_id.in_([sid for sid, st in sites.items() if st.region == region.upper()]))
    total = q.count()
    rows = q.order_by(GhostPrediction.priority_score.desc(), GhostPrediction.site_id).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total, "page": page, "page_size": page_size,
        "blind_site_count": len(sites),
        "isolation_note": "Independent predictions on BLIND sites. No reference occupancy ground truth was used during training, calibration, or thresholding.",
        "items": [{
            "site_id": p.site_id, "region": sites[p.site_id].region if p.site_id in sites else None,
            "species_id": p.species_id, "wave": p.wave,
            "estimated_occupancy": p.estimated_occupancy, "detection_prob": p.detection_prob,
            "ci_low": p.ci_low, "ci_high": p.ci_high, "uncertainty": p.uncertainty,
            "confidence_category": p.confidence_category, "effective_effort": p.effective_effort,
            "observation_coverage": p.observation_coverage, "trend_category": p.trend_category,
            "priority_score": p.priority_score, "warnings": p.warnings or [],
        } for p in rows],
    }


@router.get("/model-performance")
def model_performance(db: Session = Depends(get_db)):
    r = _latest_run(db)
    if r.status != "trained":
        return {"run_id": r.id, "trained": False, "message": "Model has not been trained yet."}
    return {"run_id": r.id, "trained": True, "model_version": r.model_version, "dataset_version": r.dataset_version, "metrics": r.model_metrics, "parameters": r.parameters}
