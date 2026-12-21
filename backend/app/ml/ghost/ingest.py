"""Mission 02 — The Ghost Population: CSV/ZIP ingestion, normalization, data-quality reporting, and CAL/BLIND separation.

Preserves raw source files untouched in `uploads/ghost_raw/<dataset_version>/`.
Never silently discards suspicious records: logs every missing value, duplicate, invalid number,
invalid duration, invalid score, and FK mismatch in the data-quality report.
"""
import csv
import io
import re
import zipfile
from datetime import datetime
from pathlib import Path
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.tables import (
    GhostRun, GhostSite, GhostSpecies, GhostHabitat, GhostSurvey,
    GhostDetectorOutput, GhostReferenceOccupancy, GhostPrediction, GhostVerificationPlan, AuditLog
)

REQUIRED_FILES = {
    "sites.csv", "species.csv", "surveys.csv",
    "detector_outputs.csv", "habitat_by_wave.csv", "reference_occupancy.csv",
}
NA_TOKENS = {"", "na", "n/a", "nan", "null", "none", "-", "?"}


def _clean_str(val):
    if val is None:
        return None
    s = str(val).strip()
    return None if s.lower() in NA_TOKENS else s


def _norm_id(val, upper=True):
    s = _clean_str(val)
    if s is None:
        return None
    s = re.sub(r"\s+", "", s)
    return s.upper() if upper else s.lower()


def _norm_wave(val):
    s = _clean_str(val)
    if s is None:
        return None
    s = re.sub(r"\s+", "", s).upper()
    m = re.match(r"^(?:WAVE)?[-_]?(\d+)$", s)
    if m:
        return f"W{m.group(1)}"
    m2 = re.match(r"^W[-_]?(\d+)$", s)
    return f"W{m2.group(1)}" if m2 else s


def _norm_modality(val):
    s = _clean_str(val)
    if s is None:
        return None
    s = s.lower()
    if "cam" in s:
        return "camera"
    if "aud" in s or "mic" in s or "acoust" in s:
        return "audio"
    return s


def _to_float(val, lo=None, hi=None):
    s = _clean_str(val)
    if s is None:
        return None, False, False  # value, is_missing, is_invalid
    try:
        v = float(s)
    except ValueError:
        return None, False, True
    if v != v:  # NaN
        return None, False, True
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        return None, False, True
    return v, False, False


def _to_int(val, lo=None, hi=None):
    v, miss, inv = _to_float(val, lo=lo, hi=hi)
    if v is None:
        return None, miss, inv
    return int(round(v)), False, False


def _to_binary(val):
    s = _clean_str(val)
    if s is None:
        return None, True, False
    sl = s.lower()
    if sl in ("1", "1.0", "true", "yes", "present", "detected"):
        return 1, False, False
    if sl in ("0", "0.0", "false", "no", "absent", "not_detected"):
        return 0, False, False
    return None, False, True


def _read_csv_bytes(raw: bytes) -> list[dict]:
    text = raw.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for r in reader:
        cleaned_row = {(k.strip().lower() if k else ""): v for k, v in r.items()}
        rows.append(cleaned_row)
    return rows


def extract_files_from_zip(raw_zip: bytes) -> dict[str, bytes]:
    out = {}
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = Path(info.filename).name.lower()
            if name.endswith(".csv"):
                out[name] = zf.read(info.filename)
    return out


def ingest_ghost_dataset(db: Session, files: dict[str, bytes], source_label: str = "uploaded", cal_sites_override: list[str] | None = None) -> dict:
    """Ingest all 6 Ghost Population CSV files, preserve raw originals, clean & normalize, and verify CAL/BLIND split."""
    norm_files = {Path(k).name.lower(): v for k, v in files.items()}
    missing_files = sorted(REQUIRED_FILES - set(norm_files))
    if missing_files:
        raise ValueError(f"Missing required Ghost Population CSV file(s): {', '.join(missing_files)}")

    version = f"ghost-{datetime.utcnow().strftime('%Y%m%d-%H%M%S')}"
    raw_dir = settings.upload_dir / "ghost_raw" / version
    raw_dir.mkdir(parents=True, exist_ok=True)
    for fname, content in norm_files.items():
        (raw_dir / fname).write_bytes(content)

    # Clear prior Mission 02 tables cleanly so each dataset ingestion is consistent
    for tbl in (GhostVerificationPlan, GhostPrediction, GhostReferenceOccupancy, GhostDetectorOutput, GhostSurvey, GhostHabitat, GhostSpecies, GhostSite):
        db.query(tbl).delete()
    db.flush()

    dq = {
        "files": {},
        "corrected_fields": 0,
        "missing_values": 0,
        "duplicate_records": 0,
        "invalid_records": 0,
        "unresolved_inconsistencies": [],
    }

    def track(fname, orig, cleaned, miss, dup, inv):
        dq["files"][fname] = {"original": orig, "cleaned": cleaned, "missing_values": miss, "duplicates": dup, "invalid": inv}
        dq["missing_values"] += miss
        dq["duplicate_records"] += dup
        dq["invalid_records"] += inv

    # 1. sites.csv
    raw_sites = _read_csv_bytes(norm_files["sites.csv"])
    seen_sites = set()
    miss = dup = inv = 0
    sites_objs = []
    explicit_split_col = False
    for r in raw_sites:
        raw_sid = r.get("site_id") or r.get("site")
        sid = _norm_id(raw_sid, upper=True)
        if raw_sid and sid and raw_sid != sid:
            dq["corrected_fields"] += 1
        if not sid:
            inv += 1; continue
        if sid in seen_sites:
            dup += 1; continue
        seen_sites.add(sid)
        reg = _norm_id(r.get("region"), upper=True) or "UNKNOWN"
        if r.get("region") and r.get("region") != reg:
            dq["corrected_fields"] += 1
        elev, m1, i1 = _to_float(r.get("elevation_m"))
        can, m2, i2 = _to_float(r.get("initial_canopy"), 0.0, 1.0)
        iso, m3, i3 = _to_float(r.get("initial_isolation"), 0.0, 100.0)
        cost, m4, i4 = _to_float(r.get("audit_cost"), 0.0)
        lat, _, _ = _to_float(r.get("lat") or r.get("latitude"), -90.0, 90.0)
        lon, _, _ = _to_float(r.get("lon") or r.get("longitude"), -180.0, 180.0)
        miss += sum(int(x) for x in (m1, m2, m3, m4))
        inv += sum(int(x) for x in (i1, i2, i3, i4))
        sp_col = _norm_id(r.get("split") or r.get("partition"), upper=True)
        if sp_col in ("CAL", "BLIND"):
            explicit_split_col = True
        sites_objs.append(GhostSite(
            site_id=sid, region=reg, elevation_m=elev, initial_canopy=can, initial_isolation=iso,
            audit_cost=cost if cost is not None else 1.0,
            split=sp_col if sp_col in ("CAL", "BLIND") else "BLIND",
            lat=lat, lon=lon,
        ))
    db.bulk_save_objects(sites_objs)
    track("sites.csv", len(raw_sites), len(sites_objs), miss, dup, inv)

    # 2. species.csv
    raw_sp = _read_csv_bytes(norm_files["species.csv"])
    seen_sp = set()
    miss = dup = inv = 0
    sp_objs = []
    for r in raw_sp:
        raw_id = r.get("species_id") or r.get("species")
        spid = _norm_id(raw_id, upper=True)
        if raw_id and spid and raw_id != spid:
            dq["corrected_fields"] += 1
        if not spid:
            inv += 1; continue
        if spid in seen_sp:
            dup += 1; continue
        seen_sp.add(spid)
        aud, m1, i1 = _to_float(r.get("audio_suitability"), 0.0, 1.0)
        cam, m2, i2 = _to_float(r.get("camera_suitability"), 0.0, 1.0)
        cw, m3, i3 = _to_float(r.get("conservation_weight"), 0.0)
        miss += sum(int(x) for x in (m1, m2, m3))
        inv += sum(int(x) for x in (i1, i2, i3))
        sp_objs.append(GhostSpecies(
            species_id=spid,
            name=_clean_str(r.get("species_name") or r.get("name") or r.get("common_name")) or spid,
            guild=(_clean_str(r.get("guild")) or "unspecified").lower(),
            audio_suitability=aud, camera_suitability=cam,
            conservation_weight=cw if cw is not None else 1.0,
        ))
    db.bulk_save_objects(sp_objs)
    track("species.csv", len(raw_sp), len(sp_objs), miss, dup, inv)

    # 3. habitat_by_wave.csv
    raw_hab = _read_csv_bytes(norm_files["habitat_by_wave.csv"])
    seen_hab = set()
    miss = dup = inv = 0
    hab_objs = []
    for r in raw_hab:
        sid = _norm_id(r.get("site_id") or r.get("site"), upper=True)
        w = _norm_wave(r.get("wave"))
        if not sid or sid not in seen_sites or not w:
            inv += 1; continue
        key = (sid, w)
        if key in seen_hab:
            dup += 1; continue
        seen_hab.add(key)
        cf, m1, i1 = _to_float(r.get("canopy_fraction"), 0.0, 1.0)
        fr, m2, i2 = _to_float(r.get("fragmentation"), 0.0, 1.0)
        di, m3, i3 = _to_float(r.get("disturbance_index"), 0.0, 1.0)
        wa, m4, i4 = _to_float(r.get("water_availability"), 0.0, 1.0)
        miss += sum(int(x) for x in (m1, m2, m3, m4))
        inv += sum(int(x) for x in (i1, i2, i3, i4))
        hab_objs.append(GhostHabitat(site_id=sid, wave=w, canopy_fraction=cf, fragmentation=fr, disturbance_index=di, water_availability=wa))
    db.bulk_save_objects(hab_objs)
    track("habitat_by_wave.csv", len(raw_hab), len(hab_objs), miss, dup, inv)

    # 4. surveys.csv
    raw_surv = _read_csv_bytes(norm_files["surveys.csv"])
    seen_surv = set()
    miss = dup = inv = 0
    surv_objs = []
    zero_active_count = 0
    for idx, r in enumerate(raw_surv):
        svid = _norm_id(r.get("survey_id"), upper=True) or f"SURV-{idx+1:06d}"
        sid = _norm_id(r.get("site_id") or r.get("site"), upper=True)
        w = _norm_wave(r.get("wave"))
        if not sid or sid not in seen_sites or not w:
            inv += 1; continue
        if svid in seen_surv:
            dup += 1; continue
        seen_surv.add(svid)
        mod = _norm_modality(r.get("modality"))
        if r.get("modality") and mod and r.get("modality") != mod:
            dq["corrected_fields"] += 1
        rep, m0, i0 = _to_int(r.get("replicate"), 0)
        sched, m1, i1 = _to_float(r.get("scheduled_minutes"), 0.0)
        act, m2, i2 = _to_float(r.get("active_minutes"), 0.0)
        if sched is not None and act is not None and act > sched * 1.05:
            dq["unresolved_inconsistencies"].append(f"Survey {svid}: active_minutes ({act}) > scheduled_minutes ({sched}); capped to scheduled.")
            act = sched; dq["corrected_fields"] += 1
        if act == 0.0:
            zero_active_count += 1
        noise, m3, i3 = _to_float(r.get("noise_index"), 0.0, 1.0)
        obs_i, m4, i4 = _to_float(r.get("obstruction_index"), 0.0, 1.0)
        rain, m5, i5 = _to_float(r.get("rain_index"), 0.0, 1.0)
        miss += sum(int(x) for x in (m0, m1, m2, m3, m4, m5))
        inv += sum(int(x) for x in (i0, i1, i2, i3, i4, i5))
        surv_objs.append(GhostSurvey(
            survey_id=svid, site_id=sid, wave=w, replicate=rep, modality=mod,
            scheduled_minutes=sched, active_minutes=act, noise_index=noise,
            obstruction_index=obs_i, rain_index=rain,
            firmware=_clean_str(r.get("firmware")),
            time_of_day=(_clean_str(r.get("time_of_day")) or "").lower() or None,
        ))
    db.bulk_save_objects(surv_objs)
    track("surveys.csv", len(raw_surv), len(surv_objs), miss, dup, inv)

    # 5. detector_outputs.csv
    raw_det = _read_csv_bytes(norm_files["detector_outputs.csv"])
    seen_det = set()
    miss = dup = inv = 0
    det_objs = []
    for r in raw_det:
        svid = _norm_id(r.get("survey_id"), upper=True)
        spid = _norm_id(r.get("species_id") or r.get("species"), upper=True)
        if not svid or svid not in seen_surv or not spid or spid not in seen_sp:
            inv += 1; continue
        key = (svid, spid)
        if key in seen_det:
            dup += 1; continue
        seen_det.add(key)
        rd, m1, i1 = _to_binary(r.get("reported_detection"))
        ms, m2, i2 = _to_float(r.get("model_score"), 0.0, 1.0)
        ec, m3, i3 = _to_int(r.get("event_count"), 0)
        miss += sum(int(x) for x in (m1, m2, m3))
        is_invalid = bool(i1 or i2 or i3)
        if is_invalid:
            inv += 1
        det_objs.append(GhostDetectorOutput(
            survey_id=svid, species_id=spid, reported_detection=rd,
            model_score=ms, event_count=ec, is_valid=not is_invalid,
        ))
    db.bulk_save_objects(det_objs)
    track("detector_outputs.csv", len(raw_det), len(det_objs), miss, dup, inv)

    # 6. reference_occupancy.csv — determines CAL vs BLIND split unless explicit manifest/override provided
    raw_ref = _read_csv_bytes(norm_files["reference_occupancy.csv"])
    seen_ref = set()
    miss = dup = inv = 0
    ref_sites = set()
    ref_rows_clean = []
    for r in raw_ref:
        sid = _norm_id(r.get("site_id") or r.get("site"), upper=True)
        spid = _norm_id(r.get("species_id") or r.get("species"), upper=True)
        w = _norm_wave(r.get("wave"))
        occ, m1, i1 = _to_binary(r.get("occupied") or r.get("reference_occupancy") or r.get("true_occupancy"))
        if not sid or sid not in seen_sites or not spid or spid not in seen_sp or not w or i1 or m1:
            inv += 1; continue
        key = (sid, spid, w)
        if key in seen_ref:
            dup += 1; continue
        seen_ref.add(key)
        ref_sites.add(sid)
        ref_rows_clean.append((sid, spid, w, occ))

    # Determine authoritative CAL/BLIND split
    if cal_sites_override is not None:
        cal_set = {_norm_id(s, upper=True) for s in cal_sites_override} & seen_sites
        split_method = "manual_override"
    elif explicit_split_col:
        cal_set = {s.site_id for s in sites_objs if s.split == "CAL"}
        split_method = "explicit_manifest_column"
    else:
        cal_set = ref_sites
        split_method = "inferred_from_reference_occupancy_coverage"

    blind_set = seen_sites - cal_set
    # Strictly isolate: only store reference occupancy for CAL sites
    ref_objs = []
    excluded_blind_labels = 0
    for sid, spid, w, occ in ref_rows_clean:
        if sid in cal_set:
            ref_objs.append(GhostReferenceOccupancy(site_id=sid, species_id=spid, wave=w, occupied=occ))
        else:
            excluded_blind_labels += 1
    db.bulk_save_objects(ref_objs)
    track("reference_occupancy.csv", len(raw_ref), len(ref_objs), miss, dup, inv)

    # Update site split column in DB
    db.flush()
    for s in db.query(GhostSite).all():
        s.split = "CAL" if s.site_id in cal_set else "BLIND"

    waves = sorted({sv.wave for sv in surv_objs})
    regions = sorted({s.region for s in sites_objs})
    dq["zero_active_minute_surveys"] = zero_active_count
    dq["unresolved_inconsistencies"] = dq["unresolved_inconsistencies"][:50]

    counts = {
        "sites": len(sites_objs), "regions": len(regions), "region_names": regions,
        "species": len(sp_objs), "waves": waves,
        "surveys": len(surv_objs), "detector_outputs": len(det_objs),
        "habitat_by_wave": len(hab_objs), "reference_occupancy": len(ref_objs),
        "cal_sites": len(cal_set), "blind_sites": len(blind_set),
    }
    split_info = {
        "method": split_method,
        "cal_site_count": len(cal_set),
        "blind_site_count": len(blind_set),
        "cal_blind_overlap": len(cal_set & blind_set),
        "excluded_blind_reference_rows": excluded_blind_labels,
        "note": "Missing reference labels on BLIND sites are NEVER treated as species absence. BLIND sites are strictly excluded from model training and threshold calibration.",
    }
    run = GhostRun(
        dataset_version=version, status="ingested", counts=counts,
        data_quality_report=dq, cal_blind_split=split_info,
        provenance={"source": source_label, "raw_preserved_dir": str(raw_dir)},
    )
    db.add(run); db.flush()
    db.add(AuditLog(actor="system", action="ghost_dataset_ingested", target_type="ghost_run", target_id=str(run.id), details=counts))
    db.commit()
    return {"run_id": run.id, "dataset_version": version, "counts": counts, "data_quality_report": dq, "cal_blind_split": split_info}
