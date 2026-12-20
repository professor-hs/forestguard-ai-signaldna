"""Sensor nodes, logical hexagonal neighbour network, event-triggered capture policy, and offline queue retry."""
import math
import uuid
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.db import get_db
from app.models.tables import SensorNode, NodeNeighbour, SensorEvent, AuditLog

router = APIRouter(prefix="/nodes")

SENSOR_LIMITATIONS = [
    {"sensor": "PIR Motion Sensor", "capability": "Detects infrared movement in its field of view.", "limitation": "Does NOT identify species, individual animals, or count animals."},
    {"sensor": "Ultrasonic Ranging Sensor", "capability": "Measures short-range proximity/distance (cm to a few metres).", "limitation": "Cannot identify species, weight, or animal health."},
    {"sensor": "Sound-Level Sensor (dB/SPL)", "capability": "Detects sound intensity spikes.", "limitation": "Detects loudness only — NOT species or biological vs non-biological source."},
    {"sensor": "Microphone + Trained Audio Model", "capability": "Classifies supported sound categories with uncertainty scores.", "limitation": "Only valid for trained/supported classes; general models are not validated local forest detectors."},
    {"sensor": "Camera + Trained Vision Model", "capability": "Produces candidate visual labels and quality/occlusion scores.", "limitation": "Partial views (tail/leg/silhouette) cannot infer exact species, age, sex, weight, or individual identity."},
    {"sensor": "GPS Module", "capability": "Provides sensor-node location and horizontal accuracy.", "limitation": "Indicates node coordinates, NOT the exact animal location; sensitive coordinates can be masked."},
]

HEX_DIRS = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]


def _audit(db: Session, action: str, target_id: str | None, details: dict, actor: str = "operator"):
    db.add(AuditLog(actor=actor, action=action, target_type="sensor_node", target_id=target_id, details=details))


def node_dict(n: SensorNode, neighbours=None):
    return {
        "id": n.id, "node_id": n.node_id, "name": n.name, "node_type": n.node_type,
        "hardware_class": n.hardware_class, "lat": n.lat, "lon": n.lon, "gps_accuracy_m": n.gps_accuracy_m,
        "spacing_m": n.spacing_m, "hex_q": n.hex_q, "hex_r": n.hex_r, "battery_pct": n.battery_pct,
        "solar_mv": n.solar_mv, "power_mode": n.power_mode, "comm_status": n.comm_status,
        "wake_rate_limit_per_hr": n.wake_rate_limit_per_hr, "wake_count_hr": n.wake_count_hr,
        "manual_override": n.manual_override, "is_simulated": n.is_simulated, "sensors": n.sensors or [],
        "config": n.config or {}, "last_seen": n.last_seen.isoformat() if n.last_seen else None,
        "neighbours": neighbours if neighbours is not None else [],
    }


def event_dict(e: SensorEvent):
    return {
        "id": e.id, "event_id": e.event_id, "node_id": e.node_id, "trigger_type": e.trigger_type,
        "sensor_readings": e.sensor_readings or {}, "camera_woken": e.camera_woken,
        "wake_policy_reason": e.wake_policy_reason, "observation_id": e.observation_id,
        "parent_event_id": e.parent_event_id, "upload_status": e.upload_status,
        "retry_count": e.retry_count, "is_simulated": e.is_simulated,
        "created_at": e.created_at.isoformat(),
    }


def _hex_to_latlon(origin_lat: float, origin_lon: float, q: int, r: int, spacing_m: float):
    x = spacing_m * (math.sqrt(3) * q + math.sqrt(3) / 2 * r)
    y = spacing_m * (1.5 * r)
    dlat = y / 111320.0
    dlon = x / (111320.0 * max(math.cos(math.radians(origin_lat)), 0.1))
    return round(origin_lat + dlat, 6), round(origin_lon + dlon, 6)


def _haversine_m(lat1, lon1, lat2, lon2):
    if None in (lat1, lon1, lat2, lon2):
        return None
    R = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * R * math.asin(math.sqrt(a)), 1)


def _evaluate_wake_policy(node: SensorNode, trigger_type: str, readings: dict) -> tuple[bool, str]:
    if node.power_mode == "shutdown" or node.manual_override:
        return False, "Blocked: node is in manual shutdown/override mode."
    if node.battery_pct is not None and node.battery_pct < 20.0:
        return False, f"Blocked: battery ({node.battery_pct:.0f}%) below 20% low-power reserve."
    if node.wake_count_hr >= node.wake_rate_limit_per_hr:
        return False, f"Rate-limited: {node.wake_count_hr}/{node.wake_rate_limit_per_hr} camera wakes this hour."
    if node.node_type == "lighting_service_node" and trigger_type != "corroboration_request":
        return False, "Lighting/service node has no primary camera capture policy for routine triggers."
    if trigger_type == "ultrasonic_proximity":
        dist = readings.get("distance_cm")
        if dist is not None and float(dist) > 350:
            return False, f"Ignored: ultrasonic reading ({dist} cm) outside 350 cm trigger threshold."
    if trigger_type == "acoustic_level":
        db_val = readings.get("sound_db")
        if db_val is not None and float(db_val) < 55:
            return False, f"Ignored: acoustic level ({db_val} dB) below 55 dB wake threshold."
    return True, f"Camera wake approved by policy for {trigger_type} (short capture window)."


@router.get("/limitations")
def limitations():
    return {
        "limitations": SENSOR_LIMITATIONS,
        "spacing_note": "Default 100 m camera-node spacing and 300 m lighting/service-node spacing are planning assumptions, not guaranteed optimal placement. Actual deployment requires site surveys for terrain, canopy, RF link budget, and habitat sensitivity.",
        "corroboration_note": "Neighbouring detections do NOT prove the same individual animal unless a validated individual-ID method supports it.",
    }


@router.get("")
def list_nodes(db: Session = Depends(get_db)):
    nodes = db.query(SensorNode).order_by(SensorNode.id).all()
    nb_map: dict[str, list] = {}
    for nb in db.query(NodeNeighbour).all():
        nb_map.setdefault(nb.node_id, []).append({"neighbour_id": nb.neighbour_id, "distance_m": nb.distance_m, "link_status": nb.link_status})
    return {
        "total": len(nodes),
        "items": [node_dict(n, nb_map.get(n.node_id, [])) for n in nodes],
        "spacing_note": "Configurable planning grid (default 100m camera / 300m service); adjust per site survey.",
    }


@router.post("", status_code=201)
def create_node(body: dict, db: Session = Depends(get_db)):
    nid = (body.get("node_id") or f"NODE-{uuid.uuid4().hex[:6].upper()}").strip()
    if db.query(SensorNode).filter_by(node_id=nid).first():
        raise HTTPException(409, f"Node '{nid}' already exists")
    n = SensorNode(
        node_id=nid,
        name=body.get("name") or nid,
        node_type=body.get("node_type") or "camera_node",
        hardware_class=body.get("hardware_class") or "ESP32-CAM",
        lat=body.get("lat"), lon=body.get("lon"), gps_accuracy_m=body.get("gps_accuracy_m", 8.0),
        spacing_m=float(body.get("spacing_m", 100.0)),
        hex_q=int(body.get("hex_q", 0)), hex_r=int(body.get("hex_r", 0)),
        battery_pct=float(body.get("battery_pct", 92.0)), solar_mv=float(body.get("solar_mv", 5100.0)),
        wake_rate_limit_per_hr=int(body.get("wake_rate_limit_per_hr", 12)),
        is_simulated=bool(body.get("is_simulated", False)),
        sensors=body.get("sensors") or ["pir", "ultrasonic", "sound_level", "mic", "camera", "gps"],
        config=body.get("config") or {},
    )
    db.add(n)
    _audit(db, "node_created", nid, {"node_type": n.node_type, "is_simulated": n.is_simulated})
    db.commit()
    return node_dict(n)


@router.post("/hex-grid", status_code=201)
def seed_hex_grid(body: dict | None = None, db: Session = Depends(get_db)):
    """Create a configurable logical hexagonal sensor network (ring=1 => 7 nodes, ring=2 => 19 nodes)."""
    b = body or {}
    origin_lat = float(b.get("origin_lat", 11.4102))
    origin_lon = float(b.get("origin_lon", 76.6950))
    spacing_m = float(b.get("spacing_m", 100.0))
    service_every_m = float(b.get("service_spacing_m", 300.0))
    ring = min(max(int(b.get("rings", 1)), 1), 2)
    is_sim = bool(b.get("is_simulated", True))
    prefix = b.get("prefix") or "NILGIRI"

    coords = []
    for q in range(-ring, ring + 1):
        for r in range(-ring, ring + 1):
            if abs(q + r) <= ring:
                coords.append((q, r))

    created = []
    coord_to_id = {}
    for idx, (q, r) in enumerate(coords):
        nid = f"{prefix}-H{q:+d}_{r:+d}".replace("+", "P").replace("-", "M")
        coord_to_id[(q, r)] = nid
        if db.query(SensorNode).filter_by(node_id=nid).first():
            continue
        lat, lon = _hex_to_latlon(origin_lat, origin_lon, q, r, spacing_m)
        is_service = (q == 0 and r == 0) or (service_every_m > 0 and idx > 0 and idx % max(int(round(service_every_m / max(spacing_m, 1))), 3) == 0)
        ntype = "lighting_service_node" if is_service else "camera_node"
        n = SensorNode(
            node_id=nid, name=f"{prefix} Hex ({q},{r})", node_type=ntype,
            hardware_class="ESP32-CAM + Solar" if ntype == "camera_node" else "ESP32 Service/Low-Impact Light",
            lat=lat, lon=lon, gps_accuracy_m=6.0, spacing_m=spacing_m, hex_q=q, hex_r=r,
            battery_pct=88.0 - (idx % 5) * 4, solar_mv=5050.0,
            power_mode="low_power", comm_status="online", is_simulated=is_sim,
            sensors=["pir", "ultrasonic", "sound_level", "mic", "camera", "bme280", "gps"] if ntype == "camera_node" else ["sound_level", "bme280", "light", "gps"],
            config={"planning_spacing_m": spacing_m, "service_spacing_m": service_every_m},
        )
        db.add(n)
        created.append(nid)
    db.flush()

    # Link logical hex neighbours
    links = 0
    for (q, r), nid in coord_to_id.items():
        n1 = db.query(SensorNode).filter_by(node_id=nid).first()
        for dq, dr in HEX_DIRS:
            nb_id = coord_to_id.get((q + dq, r + dr))
            if not nb_id:
                continue
            if not db.query(NodeNeighbour).filter_by(node_id=nid, neighbour_id=nb_id).first():
                n2 = db.query(SensorNode).filter_by(node_id=nb_id).first()
                db.add(NodeNeighbour(node_id=nid, neighbour_id=nb_id, distance_m=_haversine_m(n1.lat, n1.lon, n2.lat, n2.lon), link_status="ok"))
                links += 1
    _audit(db, "hex_grid_created", prefix, {"nodes_created": len(created), "links_created": links, "spacing_m": spacing_m, "is_simulated": is_sim})
    db.commit()
    return {"created_nodes": created, "links_created": links, "is_simulated": is_sim,
            "note": "Planning grid created. Actual placement requires field survey."}


@router.patch("/{node_id}")
def update_node(node_id: str, body: dict, db: Session = Depends(get_db)):
    n = db.query(SensorNode).filter_by(node_id=node_id).first()
    if not n:
        raise HTTPException(404, "Node not found")
    for field in ("power_mode", "comm_status", "battery_pct", "solar_mv", "manual_override", "wake_rate_limit_per_hr", "spacing_m"):
        if field in body:
            setattr(n, field, body[field])
    if body.get("reset_wake_count"):
        n.wake_count_hr = 0
    n.last_seen = datetime.utcnow()
    _audit(db, "node_updated", node_id, {k: body[k] for k in body if k in ("power_mode", "manual_override", "comm_status", "battery_pct", "wake_rate_limit_per_hr")})
    db.commit()
    return node_dict(n)


@router.post("/{node_id}/events", status_code=201)
def ingest_event(node_id: str, body: dict, db: Session = Depends(get_db)):
    """Event-triggered camera capture + optional neighbour corroboration + offline queueing."""
    n = db.query(SensorNode).filter_by(node_id=node_id).first()
    if not n:
        raise HTTPException(404, "Node not found")
    trigger = body.get("trigger_type") or "pir_motion"
    readings = body.get("sensor_readings") or {}
    woken, reason = _evaluate_wake_policy(n, trigger, readings)
    if woken:
        n.wake_count_hr += 1
    n.last_seen = datetime.utcnow()
    offline = bool(body.get("offline")) or n.comm_status == "offline"
    eid = body.get("event_id") or f"EVT-{uuid.uuid4().hex[:10].upper()}"
    ev = SensorEvent(
        event_id=eid, node_id=node_id, trigger_type=trigger, sensor_readings=readings,
        camera_woken=woken, wake_policy_reason=reason,
        observation_id=body.get("observation_id"), parent_event_id=body.get("parent_event_id"),
        upload_status="queued_offline" if offline else "synced",
        is_simulated=bool(body.get("is_simulated", n.is_simulated)),
    )
    db.add(ev)
    db.flush()

    corroborations = []
    if body.get("request_corroboration") and woken and not offline:
        nbs = db.query(NodeNeighbour).filter_by(node_id=node_id).all()
        for nb in nbs[:6]:
            nb_node = db.query(SensorNode).filter_by(node_id=nb.neighbour_id).first()
            if not nb_node:
                continue
            nb_woken, nb_reason = _evaluate_wake_policy(nb_node, "corroboration_request", {"parent_node": node_id, "distance_m": nb.distance_m})
            if nb_woken:
                nb_node.wake_count_hr += 1
            ce = SensorEvent(
                event_id=f"CORR-{uuid.uuid4().hex[:8].upper()}", node_id=nb_node.node_id,
                trigger_type="corroboration_request",
                sensor_readings={"requested_by": node_id, "distance_m": nb.distance_m},
                camera_woken=nb_woken, wake_policy_reason=nb_reason, parent_event_id=eid,
                upload_status="queued_offline" if nb_node.comm_status == "offline" else "synced",
                is_simulated=ev.is_simulated,
            )
            db.add(ce)
            corroborations.append({"node_id": nb_node.node_id, "event_id": ce.event_id, "camera_woken": nb_woken, "reason": nb_reason, "upload_status": ce.upload_status})

    _audit(db, "sensor_event_recorded", node_id, {"event_id": eid, "trigger_type": trigger, "camera_woken": woken, "corroborations": len(corroborations)})
    db.commit()
    return {
        "event": event_dict(ev),
        "corroborations": corroborations,
        "corroboration_disclaimer": "Neighbour corroboration captures contextual evidence only; it does not prove the same individual animal.",
    }


@router.get("/events/list")
def list_events(node_id: str | None = None, upload_status: str | None = None, limit: int = 100, db: Session = Depends(get_db)):
    q = db.query(SensorEvent)
    if node_id:
        q = q.filter_by(node_id=node_id)
    if upload_status:
        q = q.filter_by(upload_status=upload_status)
    rows = q.order_by(SensorEvent.id.desc()).limit(limit).all()
    return {"total": len(rows), "items": [event_dict(e) for e in rows]}


@router.post("/events/retry-queued")
def retry_queued(db: Session = Depends(get_db)):
    """Safely retry offline-queued sensor events whose nodes are back online."""
    queued = db.query(SensorEvent).filter(SensorEvent.upload_status.in_(["queued_offline", "retrying"])).all()
    synced, still_offline = 0, 0
    for e in queued:
        n = db.query(SensorNode).filter_by(node_id=e.node_id).first()
        e.retry_count += 1
        if n and n.comm_status != "offline":
            e.upload_status = "synced"
            synced += 1
        else:
            e.upload_status = "queued_offline"
            still_offline += 1
    _audit(db, "offline_queue_retried", None, {"synced": synced, "still_offline": still_offline})
    db.commit()
    return {"synced": synced, "still_offline": still_offline}
