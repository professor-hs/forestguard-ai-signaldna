"""Tests for hexagonal sensor network, event-triggered capture, neighbour corroboration, offline queue,
welfare alerts, hazard alerts, approval-only drone workflow, model approval/rollback, and audit logs."""
import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/ops.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["MODEL_DIR"] = f"{_tmp}/models"
os.environ["REPORT_DIR"] = f"{_tmp}/reports"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


def test_hex_network_capture_policy_and_corroboration():
    with TestClient(app) as c:
        lim = c.get("/api/nodes/limitations").json()
        assert len(lim["limitations"]) >= 6

        g = c.post("/api/nodes/hex-grid", json={"rings": 1, "spacing_m": 100, "is_simulated": True})
        assert g.status_code == 201
        assert len(g.json()["created_nodes"]) == 7

        nodes = c.get("/api/nodes").json()["items"]
        cam = next(n for n in nodes if n["node_type"] == "camera_node")

        # Valid PIR motion triggers camera + neighbour corroboration
        ev = c.post(f"/api/nodes/{cam['node_id']}/events", json={
            "trigger_type": "pir_motion", "sensor_readings": {"pir": 1}, "request_corroboration": True, "is_simulated": True
        })
        assert ev.status_code == 201
        assert ev.json()["event"]["camera_woken"] is True
        assert len(ev.json()["corroborations"]) >= 2

        # Low battery blocks wake
        c.patch(f"/api/nodes/{cam['node_id']}", json={"battery_pct": 12.0})
        ev2 = c.post(f"/api/nodes/{cam['node_id']}/events", json={"trigger_type": "pir_motion", "is_simulated": True})
        assert ev2.json()["event"]["camera_woken"] is False
        assert "battery" in ev2.json()["event"]["wake_policy_reason"].lower()

        # Manual shutdown override blocks wake even with full battery
        c.patch(f"/api/nodes/{cam['node_id']}", json={"battery_pct": 95.0, "manual_override": True})
        ev3 = c.post(f"/api/nodes/{cam['node_id']}/events", json={"trigger_type": "pir_motion", "is_simulated": True})
        assert ev3.json()["event"]["camera_woken"] is False

        # Offline queueing and safe retry
        c.patch(f"/api/nodes/{cam['node_id']}", json={"manual_override": False, "comm_status": "offline"})
        ev4 = c.post(f"/api/nodes/{cam['node_id']}/events", json={"trigger_type": "pir_motion", "is_simulated": True})
        assert ev4.json()["event"]["upload_status"] == "queued_offline"
        c.patch(f"/api/nodes/{cam['node_id']}", json={"comm_status": "online"})
        ret = c.post("/api/nodes/events/retry-queued").json()
        assert ret["synced"] >= 1


def test_welfare_hazard_drone_and_audit():
    with TestClient(app) as c:
        # Welfare alert (possible concern, never diagnosis)
        w = c.post("/api/welfare-alerts", json={"title": "Repeated unusual distress-like vocalisation", "is_simulated": True})
        assert w.status_code == 201
        wid = w.json()["id"]
        assert "NOT a veterinary diagnosis" in w.json()["disclaimer"]
        rw = c.patch(f"/api/welfare-alerts/{wid}", json={"review_status": "escalated_vet", "reviewed_by": "Ranger A"})
        assert rw.status_code == 200 and rw.json()["review_status"] == "escalated_vet"

        # Hazard alert requires evidence
        bad_h = c.post("/api/hazards", json={"hazard_type": "possible_fire"})
        assert bad_h.status_code == 422
        h = c.post("/api/hazards", json={"hazard_type": "possible_fire", "sensor_readings": {"temp_c": 58.2, "smoke_ppm": 420}, "is_simulated": True})
        assert h.status_code == 201
        assert "No autonomous" in h.json()["disclaimer"]

        # Drone approval-only workflow: cannot approve without operator/permission/geofence/weather/human approver
        d = c.post("/api/drone-requests", json={"purpose": "Inspect smoke plume from safe altitude", "is_simulated": True})
        assert d.status_code == 201
        did = d.json()["id"]
        assert c.patch(f"/api/drone-requests/{did}", json={"status": "in_progress"}).status_code == 409
        assert c.patch(f"/api/drone-requests/{did}", json={"status": "awaiting_authorisation"}).status_code == 200
        # Missing checks => 422
        assert c.patch(f"/api/drone-requests/{did}", json={"status": "approved", "human_approved_by": "Chief Officer"}).status_code == 422
        # Complete checks => approved => in_progress => completed
        ok = c.patch(f"/api/drone-requests/{did}", json={
            "status": "approved", "human_approved_by": "Chief Officer", "operator_name": "Pilot K",
            "permission_ref": "DGCA-2026-01", "geofence_ok": True, "weather_ok": True
        })
        assert ok.status_code == 200 and ok.json()["status"] == "approved"
        assert c.patch(f"/api/drone-requests/{did}", json={"status": "in_progress"}).status_code == 200
        assert c.patch(f"/api/drone-requests/{did}", json={"status": "completed"}).status_code == 200

        # Audit log recorded actions
        logs = c.get("/api/audit-logs").json()
        assert logs["total"] >= 5


def test_coordinate_masking_and_adaption_cost_guard():
    with TestClient(app) as c:
        up = c.post("/api/observations/upload", data={"lat": "11.41234", "lon": "76.69876", "habitat": "shola"}).json()
        oid = up["observation"]["id"]
        d_raw = c.get("/api/dashboard?mask_coords=false").json()
        d_mask = c.get("/api/dashboard?mask_coords=true").json()
        p_raw = next(p for p in d_raw["geo"] if p["id"] == oid)
        p_mask = next(p for p in d_mask["geo"] if p["id"] == oid)
        assert p_raw["lat"] == 11.41234
        assert p_mask["lat"] == 11.4 and p_mask["coords_masked"] is True

        # Adaption cost confirmation guard
        r = c.post("/api/adaption/training/start", json={"dataset_id": "ds_1", "confirm_cost": False})
        assert r.status_code == 422
