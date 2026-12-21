"""Comprehensive tests for Mission 02 — The Ghost Population.
Uses synthetic in-memory CSV fixtures strictly for automated testing (never presented as real dataset).
"""
import io
import os
import tempfile
import zipfile
import numpy as np
import pytest

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/ghost_test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["MODEL_DIR"] = f"{_tmp}/models"
os.environ["REPORT_DIR"] = f"{_tmp}/reports"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.database.db import SessionLocal  # noqa: E402
from app.models.tables import GhostReferenceOccupancy, GhostSite  # noqa: E402
from app.ml.ghost.occupancy import train_and_predict  # noqa: E402
from app.ml.ghost.optimizer import validate_selection  # noqa: E402


def _make_synthetic_zip():
    rng = np.random.default_rng(42)
    regions = ["CENTRAL", "NORTH", "SOUTH"]
    waves = ["W0", "W1", "W2", "W3"]

    # 18 sites (6 per region): first 3 per region are CAL (9 CAL), last 3 per region are BLIND (9 BLIND)
    sites_lines = ["site_id,region,elevation_m,initial_canopy,initial_isolation,audit_cost"]
    site_ids = []
    for r_idx, reg in enumerate(regions):
        for k in range(6):
            idx = r_idx * 6 + k + 1
            sid = f"SITE-{idx:03d}"
            site_ids.append((sid, reg, k < 3))
            # Introduce messy casing/whitespace on one row + duplicate row to test cleaning
            raw_sid = f"  site-{idx:03d} " if idx == 1 else sid
            cost = 3 + (k % 4)
            sites_lines.append(f"{raw_sid},{reg.lower() if idx == 1 else reg},{1200 + idx * 20},{0.75 - 0.05 * k:.2f},{0.2 + 0.1 * k:.2f},{cost}")
    sites_lines.append("SITE-001,CENTRAL,1220,0.75,0.20,3")  # exact duplicate site

    species_lines = [
        "species_id,name,guild,audio_suitability,camera_suitability,conservation_weight",
        "SP-01,Nilgiri Thrush,bird,0.85,0.40,2.5",
        "SP-02,Malabar Civet,mammal,0.30,0.85,3.0",
        "SP-03,Shola Frog,amphibian,0.90,0.15,2.0",
    ]
    sp_ids = ["SP-01", "SP-02", "SP-03"]

    hab_lines = ["site_id,wave,canopy_fraction,fragmentation,disturbance_index,water_availability"]
    for sid, reg, _ in site_ids:
        for wi, w in enumerate(waves):
            can = max(0.2, 0.8 - (0.1 * wi if reg == "SOUTH" else 0.01 * wi))
            hab_lines.append(f"{sid}, {w.lower()} ,{can:.2f},{0.2 + 0.05 * wi:.2f},{0.15 + 0.08 * wi:.2f},0.70")

    surv_lines = ["survey_id,site_id,wave,replicate,modality,scheduled_minutes,active_minutes,noise_index,obstruction_index,rain_index,firmware,time_of_day"]
    det_lines = ["survey_id,species_id,reported_detection,model_score,event_count"]
    ref_lines = ["site_id,species_id,wave,occupied"]

    sv_num = 0
    for sid, reg, is_cal in site_ids:
        for wi, w in enumerate(waves):
            for sp in sp_ids:
                # True occupancy: declines genuinely in SOUTH for SP-01; stays high in CENTRAL despite coverage drop
                p_true = 0.85 - (0.20 * wi if (reg == "SOUTH" and sp == "SP-01") else 0.0)
                occ = int(rng.random() < p_true)
                if is_cal:
                    ref_lines.append(f"{sid},{sp},{w},{occ}")
            for rep in (1, 2):
                sv_num += 1
                svid = f"SV-{sv_num:05d}"
                mod = " camera " if rep == 1 else "audio"
                sched = 60.0
                # Zero active minutes edge case on SITE-001 W3 rep 1
                if sid == "SITE-001" and w == "W3" and rep == 1:
                    act = 0.0
                elif reg == "CENTRAL" and wi >= 2:
                    act = 15.0  # coverage drop -> apparent decline in raw detections
                else:
                    act = 55.0
                noise = 0.85 if (reg == "CENTRAL" and wi >= 2) else 0.20
                surv_lines.append(f"{svid},{sid}, {w} ,{rep},{mod},{sched},{act},{noise},0.20,0.15,v2.1,dawn")
                for sp in sp_ids:
                    if sv_num == 5 and sp == "SP-03":
                        # Missing / invalid detector output edge case
                        det_lines.append(f"{svid},{sp},NA,1.45,0")
                        continue
                    det_prob = 0.0 if act <= 0 else (0.75 * (act / sched) * (1.0 - 0.6 * noise))
                    y = int(rng.random() < det_prob)
                    det_lines.append(f"{svid},{sp},{y},{0.85 if y else 0.12:.2f},{y}")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("sites.csv", "\n".join(sites_lines))
        zf.writestr("species.csv", "\n".join(species_lines))
        zf.writestr("habitat_by_wave.csv", "\n".join(hab_lines))
        zf.writestr("surveys.csv", "\n".join(surv_lines))
        zf.writestr("detector_outputs.csv", "\n".join(det_lines))
        zf.writestr("reference_occupancy.csv", "\n".join(ref_lines))
    buf.seek(0)
    return buf


def test_full_ghost_population_pipeline_and_constraints():
    with TestClient(app) as c:
        z = _make_synthetic_zip()
        r = c.post("/api/ghost-population/ingest", files={"zip_file": ("mission02.zip", z, "application/zip")})
        assert r.status_code == 201, r.text
        data = r.json()
        assert data["counts"]["sites"] == 18
        assert data["counts"]["cal_sites"] == 9
        assert data["counts"]["blind_sites"] == 9
        assert data["cal_blind_split"]["cal_blind_overlap"] == 0
        # Cleaning caught duplicates, whitespace/casing normalization, invalid detector score (>1.0), and zero-active survey
        dq = data["data_quality_report"]
        assert dq["duplicate_records"] >= 1
        assert dq["corrected_fields"] >= 1
        assert dq["invalid_records"] >= 1
        assert dq["zero_active_minute_surveys"] >= 1

        # Train strictly on CAL and run MILP optimization
        tr = c.post("/api/ghost-population/train", json={"budget_limit": 30, "min_per_region": 2})
        assert tr.status_code == 200, tr.text
        tjson = tr.json()
        assert "brier_score" in tjson["metrics"]["occupancy_model"]
        assert "brier_score" in tjson["metrics"]["raw_detection_baseline"]

        # Verify field-verification plan satisfies budget <= 30 and >= 2 sites per region
        plan = tjson["field_verification"]
        assert plan["feasible"] is True
        assert plan["total_cost"] <= 30.0
        assert all(cnt >= 2 for cnt in plan["regional_counts"].values())
        assert set(plan["regional_counts"].keys()) == {"CENTRAL", "NORTH", "SOUTH"}

        # Verify all read endpoints work completely offline
        assert c.get("/api/ghost-population/overview").json()["model_trained"] is True
        assert c.get("/api/ghost-population/data-quality").status_code == 200
        assert c.get("/api/ghost-population/occupancy?wave=W3").json()["total"] > 0
        assert c.get("/api/ghost-population/species-trends").json()["items"]
        assert len(c.get("/api/ghost-population/regional-trends").json()["items"]) == 3
        assert c.get("/api/ghost-population/observation-bias").json()["by_wave"]
        assert c.get("/api/ghost-population/model-performance").json()["trained"] is True

        # Verify BLIND predictions never contain ground truth column and only return BLIND sites
        bp = c.get("/api/ghost-population/blind-predictions").json()
        assert bp["blind_site_count"] == 9
        assert bp["total"] > 0
        for item in bp["items"]:
            assert "occupied" not in item
            assert "reference_occupancy" not in item

        # Verify zero-active-minute site W3 is NOT forced to 0.0 occupancy
        occ_s1 = c.get("/api/ghost-population/occupancy?wave=W3").json()["items"]
        s1_w3 = [x for x in occ_s1 if x["site_id"] == "SITE-001"]
        assert s1_w3 and all(x["estimated_occupancy"] > 0.01 for x in s1_w3)

        # Infeasible budget must be clearly reported, never silently violated
        infeas = c.post("/api/ghost-population/field-verification/optimize", json={"budget_limit": 5, "min_per_region": 2}).json()
        assert infeas["feasible"] is False


def test_budget_and_region_validation_rejects_violations():
    site_rows = [
        {"site_id": "S1", "region": "CENTRAL", "audit_cost": 18.0, "priority": 0.9},
        {"site_id": "S2", "region": "CENTRAL", "audit_cost": 15.0, "priority": 0.8},
        {"site_id": "S3", "region": "NORTH", "audit_cost": 5.0, "priority": 0.7},
        {"site_id": "S4", "region": "NORTH", "audit_cost": 5.0, "priority": 0.6},
    ]
    # Exceeding 30 resource units must fail validation
    v_over = validate_selection(site_rows, {"S1", "S2", "S3", "S4"}, budget_limit=30.0, min_per_region=2)
    assert v_over["valid"] is False
    assert any("exceeds budget" in m for m in v_over["violations"])

    # Fewer than 2 sites in a region must fail validation
    v_reg = validate_selection(site_rows, {"S3", "S4"}, budget_limit=30.0, min_per_region=2)
    assert v_reg["valid"] is False
    assert any("CENTRAL" in m for m in v_reg["violations"])


def test_blind_leakage_into_training_fails_validation():
    """A BLIND record entering model training MUST fail validation with ValueError."""
    db = SessionLocal()
    try:
        blind_site = db.query(GhostSite).filter_by(split="BLIND").first()
        assert blind_site is not None
        # Inject an unauthorized BLIND reference row and verify train_and_predict rejects it
        leaked = GhostReferenceOccupancy(site_id=blind_site.site_id, species_id="SP-01", wave="W0", occupied=1)
        db.add(leaked)
        db.commit()
        with pytest.raises(ValueError, match="BLIND site leakage"):
            train_and_predict(db)
        db.delete(leaked)
        db.commit()
    finally:
        db.close()
