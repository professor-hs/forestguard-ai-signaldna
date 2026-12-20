import json
from pathlib import Path
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response, FileResponse
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.db import get_db
from app.models.tables import UnknownCluster, ClusterMember, DiscoveryDossier, Observation
from app.api.common import obs_dict, run_job, progress_cb
from app.ml.clustering.discovery import run_clustering, POOL
from app.reports.pdf import dossier_pdf

router = APIRouter(prefix="/discoveries")


def cl_dict(c):
    s = c.stats or {}
    p = s.get("priority", {}).get("components", {})
    return {"id": c.id, "code": c.code, "status": c.status, "size": c.size, "priority": c.priority,
            "novelty": p.get("novelty"), "recurrence": p.get("recurrence"), "reliability": p.get("reliability"),
            "distinct_recordings": s.get("distinct_recordings"), "n_locations": s.get("n_locations"),
            "avg_similarity": s.get("avg_similarity"), "first_observed": s.get("first_observed"), "last_observed": s.get("last_observed"),
            "modality_counts": s.get("modality_counts"), "demo_data_members": s.get("demo_data_members"),
            "investigation_status": c.investigation_status, "centroid_2d": c.centroid_2d, "updated_at": c.updated_at.isoformat()}


@router.get("")
def list_clusters(sort: str = "priority", order: str = "desc", q: str | None = None, status: str = "active", db: Session = Depends(get_db)):
    qs = db.query(UnknownCluster)
    if status != "all": qs = qs.filter_by(status=status)
    if q: qs = qs.filter(UnknownCluster.code.ilike(f"%{q}%"))
    items = [cl_dict(c) for c in qs.all()]
    if items and sort not in items[0]: raise HTTPException(400, f"Cannot sort by '{sort}'")
    items.sort(key=lambda x: (x.get(sort) is None, x.get(sort) or 0), reverse=(order == "desc"))
    return {"total": len(items), "items": items}


@router.get("/embedding")
def embedding(db: Session = Depends(get_db)):
    """2D coordinates of all cluster members for the explorer (real projection of stored embeddings)."""
    pts = []
    for m, c in db.query(ClusterMember, UnknownCluster).join(UnknownCluster, UnknownCluster.id == ClusterMember.cluster_id).filter(UnknownCluster.status == "active"):
        pts.append({"observation_id": m.observation_id, "cluster_id": c.id, "code": c.code, "x": m.x, "y": m.y})
    return {"points": pts}


@router.post("/cluster", status_code=202)
def cluster(body: dict | None = None):
    b = body or {}
    return {"job_id": run_job("cluster", b, lambda s, j: run_clustering(s, eps=b.get("eps"), min_samples=b.get("min_samples"), progress=progress_cb(s, j)))}


def _get(db, cid):
    c = db.get(UnknownCluster, cid)
    if not c: raise HTTPException(404, "Cluster not found")
    return c


@router.get("/{cid}")
def detail(cid: int, db: Session = Depends(get_db)):
    c = _get(db, cid)
    mem = db.query(ClusterMember).filter_by(cluster_id=cid).all()
    obs = {o.id: o for o in db.query(Observation).filter(Observation.id.in_([m.observation_id for m in mem])).all()}
    return {**cl_dict(c), "stats": c.stats, "members": [{**obs_dict(obs[m.observation_id]), "x": m.x, "y": m.y, "similarity_to_centroid": m.similarity_to_centroid}
                                                         for m in mem if m.observation_id in obs]}


@router.patch("/{cid}")
def update(cid: int, body: dict, db: Session = Depends(get_db)):
    c = _get(db, cid)
    if body.get("investigation_status") not in ("pending", "in_review", "verified_known", "rejected", "confirmed_by_expert"):
        raise HTTPException(422, "Invalid investigation_status")
    c.investigation_status = body["investigation_status"]; db.commit()
    return cl_dict(c)


@router.get("/{cid}/dossier")
def dossier(cid: int, db: Session = Depends(get_db)):
    _get(db, cid)
    d = db.query(DiscoveryDossier).filter_by(cluster_id=cid).first()
    if not d: raise HTTPException(404, "Dossier not generated yet")
    return d.content


@router.get("/{cid}/export")
def export(cid: int, format: str = "json", db: Session = Depends(get_db)):
    c = _get(db, cid)
    d = db.query(DiscoveryDossier).filter_by(cluster_id=cid).first()
    if not d: raise HTTPException(404, "Dossier not generated yet")
    if format == "json":
        return Response(json.dumps(d.content, indent=1, default=str), media_type="application/json",
                        headers={"Content-Disposition": f"attachment; filename={c.code}_dossier.json"})
    if format == "pdf":
        p = settings.report_dir / f"{c.code}_dossier.pdf"
        dossier_pdf(p, d.content)
        return FileResponse(p, media_type="application/pdf", filename=p.name)
    raise HTTPException(400, "format must be json or pdf")
