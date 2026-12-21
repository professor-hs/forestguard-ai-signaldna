"""Welfare review alerts, environmental hazard alerts, approval-only drone requests, and audit logs.

Strict scientific and conservation guardrails:
- Welfare alerts are 'possible welfare concerns', NEVER diagnoses. No autonomous intervention.
- Hazard alerts are uncertified sensor indicators requiring human verification. No autonomous fire suppression.
- Drone requests NEVER auto-launch; require operator, permissions, geofence, weather checks, and explicit human approval.
- Predator deterrence audio playback is NOT implemented by design.
"""
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.db import get_db
from app.models.tables import WelfareAlert, HazardEvent, DroneRequest, AuditLog, ObservationReview, Observation

router = APIRouter()


def _audit(db: Session, action: str, target_type: str, target_id: str | None, details: dict, actor: str = "operator"):
    db.add(AuditLog(actor=actor, action=action, target_type=target_type, target_id=target_id, details=details))


# ------------------------------------------------------------------ Welfare alerts
def welfare_dict(w: WelfareAlert):
    return {
        "id": w.id, "observation_id": w.observation_id, "node_id": w.node_id, "title": w.title,
        "concern_type": w.concern_type, "evidence": w.evidence or {}, "baseline_change": w.baseline_change,
        "model_version": w.model_version, "uncertainty": w.uncertainty, "location_quality": w.location_quality,
        "review_status": w.review_status, "reviewed_by": w.reviewed_by, "review_notes": w.review_notes,
        "recommended_action": w.recommended_action, "is_simulated": w.is_simulated,
        "disclaimer": "Possible welfare concern for expert review — NOT a veterinary diagnosis.",
        "created_at": w.created_at.isoformat(),
    }


@router.get("/welfare-alerts")
def list_welfare(review_status: str | None = None, db: Session = Depends(get_db)):
    q = db.query(WelfareAlert)
    if review_status:
        q = q.filter_by(review_status=review_status)
    rows = q.order_by(WelfareAlert.id.desc()).limit(200).all()
    return {"total": len(rows), "items": [welfare_dict(r) for r in rows]}


@router.post("/welfare-alerts", status_code=201)
def create_welfare(body: dict, db: Session = Depends(get_db)):
    if not body.get("title"):
        raise HTTPException(422, "title is required")
    w = WelfareAlert(
        observation_id=body.get("observation_id"),
        node_id=body.get("node_id"),
        title=body["title"],
        concern_type=body.get("concern_type") or "unusual_vocalization",
        evidence=body.get("evidence") or {},
        baseline_change=body.get("baseline_change") or "Deviation from baseline activity/vocalisation pattern.",
        model_version=body.get("model_version") or "rule-baseline-v1",
        uncertainty=body.get("uncertainty") or "Unusual calls or immobility do not prove fear, pain, injury, or disease; requires field/veterinary inspection.",
        location_quality=body.get("location_quality") or "Node coordinates (not exact animal position)",
        recommended_action=body.get("recommended_action") or "Review by authorised forest officers or wildlife veterinarians. Do not autonomously feed, medicate, or handle wildlife.",
        is_simulated=bool(body.get("is_simulated", False)),
    )
    db.add(w); db.flush()
    _audit(db, "welfare_alert_created", "welfare_alert", str(w.id), {"concern_type": w.concern_type, "is_simulated": w.is_simulated})
    db.commit()
    return welfare_dict(w)


@router.patch("/welfare-alerts/{wid}")
def review_welfare(wid: int, body: dict, db: Session = Depends(get_db)):
    w = db.get(WelfareAlert, wid)
    if not w:
        raise HTTPException(404, "Welfare alert not found")
    status = body.get("review_status")
    if status not in ("pending", "under_review", "escalated_vet", "dismissed"):
        raise HTTPException(422, "Invalid review_status")
    w.review_status = status
    w.reviewed_by = body.get("reviewed_by") or "forest_officer"
    w.review_notes = body.get("review_notes")
    _audit(db, "welfare_alert_reviewed", "welfare_alert", str(wid), {"review_status": status, "reviewed_by": w.reviewed_by}, actor=w.reviewed_by)
    db.commit()
    return welfare_dict(w)


# ------------------------------------------------------------------ Hazard events
def hazard_dict(h: HazardEvent):
    return {
        "id": h.id, "node_id": h.node_id, "observation_id": h.observation_id, "hazard_type": h.hazard_type,
        "evidence": h.evidence or {}, "sensor_readings": h.sensor_readings or {}, "uncertainty": h.uncertainty,
        "review_status": h.review_status, "reviewed_by": h.reviewed_by, "review_notes": h.review_notes,
        "is_simulated": h.is_simulated,
        "disclaimer": "Uncertified hazard indicator only. No autonomous water collection or fire suppression.",
        "created_at": h.created_at.isoformat(),
    }


@router.get("/hazards")
def list_hazards(review_status: str | None = None, db: Session = Depends(get_db)):
    q = db.query(HazardEvent)
    if review_status:
        q = q.filter_by(review_status=review_status)
    rows = q.order_by(HazardEvent.id.desc()).limit(200).all()
    return {"total": len(rows), "items": [hazard_dict(r) for r in rows]}


@router.post("/hazards", status_code=201)
def create_hazard(body: dict, db: Session = Depends(get_db)):
    evidence = body.get("evidence") or {}
    readings = body.get("sensor_readings") or {}
    if not evidence and not readings:
        raise HTTPException(422, "Provide optical, thermal, smoke, or temperature evidence/sensor_readings to create a hazard alert.")
    h = HazardEvent(
        node_id=body.get("node_id"),
        observation_id=body.get("observation_id"),
        hazard_type=body.get("hazard_type") or "possible_fire",
        evidence=evidence, sensor_readings=readings,
        uncertainty=body.get("uncertainty") or "Not a certified fire detection system; verify visually/on-site before dispatching suppression.",
        is_simulated=bool(body.get("is_simulated", False)),
    )
    db.add(h); db.flush()
    _audit(db, "hazard_alert_created", "hazard_event", str(h.id), {"hazard_type": h.hazard_type, "is_simulated": h.is_simulated})
    db.commit()
    return hazard_dict(h)


@router.patch("/hazards/{hid}")
def review_hazard(hid: int, body: dict, db: Session = Depends(get_db)):
    h = db.get(HazardEvent, hid)
    if not h:
        raise HTTPException(404, "Hazard event not found")
    status = body.get("review_status")
    if status not in ("pending", "acknowledged", "dispatched_human", "resolved", "false_alarm"):
        raise HTTPException(422, "Invalid review_status")
    h.review_status = status
    h.reviewed_by = body.get("reviewed_by") or "forest_officer"
    h.review_notes = body.get("review_notes")
    _audit(db, "hazard_alert_reviewed", "hazard_event", str(hid), {"review_status": status, "reviewed_by": h.reviewed_by}, actor=h.reviewed_by)
    db.commit()
    return hazard_dict(h)


# ------------------------------------------------------------------ Drone requests (approval-only)
def drone_dict(d: DroneRequest):
    return {
        "id": d.id, "alert_type": d.alert_type, "alert_id": d.alert_id, "node_id": d.node_id, "purpose": d.purpose,
        "target_lat": d.target_lat, "target_lon": d.target_lon, "status": d.status,
        "operator_name": d.operator_name, "permission_ref": d.permission_ref,
        "geofence_ok": d.geofence_ok, "weather_ok": d.weather_ok,
        "human_approved_by": d.human_approved_by,
        "approved_at": d.approved_at.isoformat() if d.approved_at else None,
        "rejection_reason": d.rejection_reason, "is_simulated": d.is_simulated,
        "policy": "Approval-only workflow. Drones are NEVER launched automatically and must never pursue or approach wildlife.",
        "created_at": d.created_at.isoformat(), "updated_at": d.updated_at.isoformat(),
    }


@router.get("/drone-requests")
def list_drones(status: str | None = None, db: Session = Depends(get_db)):
    q = db.query(DroneRequest)
    if status:
        q = q.filter_by(status=status)
    rows = q.order_by(DroneRequest.id.desc()).limit(200).all()
    return {"total": len(rows), "items": [drone_dict(r) for r in rows]}


@router.post("/drone-requests", status_code=201)
def create_drone_request(body: dict, db: Session = Depends(get_db)):
    if not body.get("purpose"):
        raise HTTPException(422, "purpose is required")
    d = DroneRequest(
        alert_type=body.get("alert_type") or "manual",
        alert_id=body.get("alert_id"),
        node_id=body.get("node_id"),
        purpose=body["purpose"],
        target_lat=body.get("target_lat"), target_lon=body.get("target_lon"),
        status="proposed",
        operator_name=body.get("operator_name"),
        permission_ref=body.get("permission_ref"),
        geofence_ok=bool(body.get("geofence_ok", False)),
        weather_ok=bool(body.get("weather_ok", False)),
        is_simulated=bool(body.get("is_simulated", True)),
    )
    db.add(d); db.flush()
    _audit(db, "drone_request_proposed", "drone_request", str(d.id), {"purpose": d.purpose, "is_simulated": d.is_simulated})
    db.commit()
    return drone_dict(d)


@router.patch("/drone-requests/{did}")
def transition_drone(did: int, body: dict, db: Session = Depends(get_db)):
    d = db.get(DroneRequest, did)
    if not d:
        raise HTTPException(404, "Drone request not found")
    for f in ("operator_name", "permission_ref", "geofence_ok", "weather_ok", "rejection_reason"):
        if f in body:
            setattr(d, f, body[f])
    new_status = body.get("status")
    if new_status:
        allowed = {
            "proposed": {"awaiting_authorisation", "rejected"},
            "awaiting_authorisation": {"approved", "rejected"},
            "approved": {"in_progress", "rejected"},
            "in_progress": {"completed"},
            "rejected": set(),
            "completed": set(),
        }
        if new_status not in allowed.get(d.status, set()):
            raise HTTPException(409, f"Invalid transition {d.status} -> {new_status}")
        if new_status == "approved":
            approver = (body.get("human_approved_by") or "").strip()
            if not (approver and d.operator_name and d.permission_ref and d.geofence_ok and d.weather_ok):
                raise HTTPException(422, "Approval requires human_approved_by, operator_name, permission_ref, geofence_ok=true, and weather_ok=true.")
            d.human_approved_by = approver
            d.approved_at = datetime.utcnow()
        if new_status == "in_progress" and not d.human_approved_by:
            raise HTTPException(403, "Cannot start drone task without explicit human approval.")
        d.status = new_status
    d.updated_at = datetime.utcnow()
    _audit(db, f"drone_request_{d.status}", "drone_request", str(did),
           {"status": d.status, "human_approved_by": d.human_approved_by, "is_simulated": d.is_simulated},
           actor=body.get("human_approved_by") or body.get("actor") or "operator")
    db.commit()
    return drone_dict(d)


# ------------------------------------------------------------------ Audit logs
@router.get("/audit-logs")
def list_audit_logs(action: str | None = None, target_type: str | None = None, limit: int = 200, db: Session = Depends(get_db)):
    q = db.query(AuditLog)
    if action:
        q = q.filter(AuditLog.action.ilike(f"%{action}%"))
    if target_type:
        q = q.filter_by(target_type=target_type)
    rows = q.order_by(AuditLog.id.desc()).limit(limit).all()
    return {"total": len(rows), "items": [
        {"id": r.id, "actor": r.actor, "action": r.action, "target_type": r.target_type,
         "target_id": r.target_id, "details": r.details or {}, "created_at": r.created_at.isoformat()}
        for r in rows
    ]}


# ------------------------------------------------------------------ Field Scientist Reviews (never overwrites model output)
@router.get("/reviews")
def list_reviews(observation_id: int | None = None, limit: int = 100, db: Session = Depends(get_db)):
    q = db.query(ObservationReview)
    if observation_id is not None:
        q = q.filter_by(observation_id=observation_id)
    rows = q.order_by(ObservationReview.id.desc()).limit(limit).all()
    return {"total": len(rows), "items": [
        {"id": r.id, "observation_id": r.observation_id, "reviewer": r.reviewer, "decision": r.decision,
         "suggested_species": r.suggested_species, "notes": r.notes,
         "original_model_category": r.original_model_category, "original_model_species": r.original_model_species,
         "created_at": r.created_at.isoformat()}
        for r in rows
    ]}


@router.post("/reviews", status_code=201)
def create_review(body: dict, db: Session = Depends(get_db)):
    oid = body.get("observation_id")
    decision = body.get("decision")
    reviewer = (body.get("reviewer") or "Field Scientist").strip()
    if not oid or decision not in ("accepted", "rejected", "unresolved", "confirmed_unknown_candidate"):
        raise HTTPException(422, "Provide observation_id and decision in (accepted|rejected|unresolved|confirmed_unknown_candidate).")
    obs = db.get(Observation, int(oid))
    if not obs:
        raise HTTPException(404, "Observation not found")
    rev = ObservationReview(
        observation_id=obs.id, reviewer=reviewer, decision=decision,
        suggested_species=body.get("suggested_species"), notes=body.get("notes"),
        original_model_category=obs.category, original_model_species=obs.predicted_species,
    )
    db.add(rev); db.flush()
    _audit(db, "observation_reviewed", "observation", str(obs.id), {"decision": decision, "reviewer": reviewer, "original_model_preserved": True}, actor=reviewer)
    db.commit()
    return {"id": rev.id, "observation_id": obs.id, "reviewer": reviewer, "decision": decision,
            "original_model_category": obs.category, "original_model_species": obs.predicted_species,
            "note": "Original model prediction preserved untouched alongside reviewer decision."}


@router.get("/ecological-context/{oid}")
def ecological_context(oid: int, db: Session = Depends(get_db)):
    from app.ml.fusion.plausibility import assess_plausibility
    obs = db.get(Observation, oid)
    if not obs:
        raise HTTPException(404, "Observation not found")
    return assess_plausibility(db, obs, obs.predicted_species or obs.label)
