"""Scientific reports + the 'Run Discovery Expedition' demonstration workflow."""
import json
from datetime import datetime
from pathlib import Path
import httpx
from collections import Counter
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.db import get_db
from app.models.tables import InvestigationReport, Observation, UnknownCluster, DiscoveryDossier, ModelRegistry
from app.api.common import run_job, progress_cb
from app.integrations.http import cached_get, HEADERS
from app.integrations import clients as c
from app.services import pipeline
from app.ml.clustering.discovery import run_clustering
from app.reports.pdf import expedition_pdf

router = APIRouter()


def build_report(db: Session, title="Biodiversity discovery report"):
    obs = db.query(Observation).all()
    cats = Counter((o.category or "pending") for o in obs)
    clusters = db.query(UnknownCluster).filter_by(status="active").order_by(UnknownCluster.priority.desc()).all()
    rows = []
    for cl in clusters:
        p = (cl.stats or {}).get("priority", {}).get("components", {})
        rows.append({"code": cl.code, "size": cl.size, "recordings": (cl.stats or {}).get("distinct_recordings"), "novelty": p.get("novelty"),
                     "recurrence": p.get("recurrence"), "reliability": p.get("reliability"), "priority": cl.priority})
    demo = sum(1 for o in obs if o.is_demo)
    models = db.query(ModelRegistry).order_by(ModelRegistry.id.desc()).limit(5).all()
    return {"title": title, "generated_at": datetime.utcnow().isoformat(),
            "disclaimer": "Clusters are unconfirmed pattern candidates ranked for scientific follow-up. None is a verified new species.",
            "totals": {"observations": len(obs), "demo_observations": demo, "analysed": sum(1 for o in obs if o.status == "analyzed"),
                       "active_clusters": len(clusters), "models_registered": db.query(ModelRegistry).count()},
            "categories": dict(cats), "clusters": rows,
            "provenance": [f"{demo} observation(s) are DEMO/public sample data (not field discoveries)."] +
                          [f"{k}: {v} observation(s)" for k, v in Counter(o.source for o in obs).items()],
            "limitations": ["Embeddings use handcrafted acoustic/visual descriptors (or ResNet-18 if enabled); they are baselines, not proof of taxonomic novelty.",
                            "Open-set thresholds depend on the size of the labelled reference library; see calibration status in each dossier.",
                            "Noise categories are rule-based spectral heuristics.",
                            "Recommended models: " + ", ".join(f"{m.kind} v{m.version} ({m.origin})" for m in models) if models else "No trained models registered."]}


@router.post("/reports/generate", status_code=201)
def generate(body: dict | None = None, db: Session = Depends(get_db)):
    rep = build_report(db, (body or {}).get("title") or "Biodiversity discovery report")
    r = InvestigationReport(title=rep["title"], content=rep); db.add(r); db.flush()
    p = settings.report_dir / f"report_{r.id}.pdf"
    expedition_pdf(p, rep); r.pdf_path = str(p); db.commit()
    return {"id": r.id, "title": r.title, "created_at": r.created_at.isoformat()}


@router.get("/reports")
def reports(db: Session = Depends(get_db)):
    return [{"id": r.id, "title": r.title, "kind": r.kind, "created_at": r.created_at.isoformat(), "summary": r.content.get("totals")}
            for r in db.query(InvestigationReport).order_by(InvestigationReport.id.desc()).all()]


@router.get("/reports/{rid}/download")
def download(rid: int, format: str = "pdf", db: Session = Depends(get_db)):
    r = db.get(InvestigationReport, rid)
    if not r: raise HTTPException(404, "Report not found")
    if format == "json":
        return Response(json.dumps(r.content, indent=1, default=str), media_type="application/json", headers={"Content-Disposition": f"attachment; filename=report_{rid}.json"})
    if not r.pdf_path or not Path(r.pdf_path).exists(): raise HTTPException(404, "PDF missing")
    return FileResponse(r.pdf_path, media_type="application/pdf", filename=f"report_{rid}.pdf")


# ---------------------------------------------------------------- demo expedition
DEMO_DEFAULT = {"lat": 11.41, "lng": 76.70, "radius_km": 150, "per_page": 60, "iconic_taxa": "Aves,Reptilia,Amphibia,Mammalia,Insecta", "holdout_fraction": 0.25}


def expedition(db: Session, job, cfg: dict):
    cfg = {**DEMO_DEFAULT, **cfg}
    prog = progress_cb(db, job)
    steps = []
    def step(name, **kw): steps.append({"step": name, "at": datetime.utcnow().isoformat(), **kw}); job.result = {"steps": steps}; db.commit()
    prog(0.03, "1/10 Loading real public observations (iNaturalist, licensed photos)")
    r = cached_get(db, "inaturalist", f"{c.INAT}/observations", {"lat": cfg["lat"], "lng": cfg["lng"], "radius": cfg["radius_km"], "quality_grade": "research",
                   "photos": "true", "photo_license": "cc0,cc-by,cc-by-nc,cc-by-sa,cc-by-nc-sa", "per_page": cfg["per_page"], "iconic_taxa": cfg["iconic_taxa"],
                   "order_by": "votes", "d1": cfg.get("d1")})
    if not r["available"]:
        step("fetch", ok=False, error=r["error"])
        raise RuntimeError(f"iNaturalist unavailable - expedition cannot load real sample data: {r['error']}")
    results = r["data"].get("results", [])
    step("fetch", ok=True, n=len(results), source_url=r["source_url"])
    prog(0.12, "2/10 Retrieving photos and extracting visual features")
    created = []
    with httpx.Client(timeout=settings.http_timeout, headers=HEADERS, follow_redirects=True) as cl:
        for i, o in enumerate(results):
            if db.query(Observation).filter_by(source="inaturalist", source_id=str(o["id"])).first(): continue
            t = o.get("taxon") or {}; ph = (o.get("photos") or [{}])[0]
            url = (ph.get("url") or "").replace("square", "medium")
            if not url or not t.get("name") or not o.get("location"): continue
            try:
                resp = cl.get(url); resp.raise_for_status()
            except httpx.HTTPError:
                continue
            dest = settings.upload_dir / "image" / f"inat_{o['id']}.jpg"; dest.parent.mkdir(exist_ok=True, parents=True); dest.write_bytes(resp.content)
            lat, lon = o["location"].split(",")
            obs = Observation(source="inaturalist", source_id=str(o["id"]), source_url=o.get("uri"), license=ph.get("license_code") or "unspecified",
                              attribution=ph.get("attribution"), is_demo=True, group_id=f"inat-{o['id']}", label=pipeline.standardise_species(t["name"]),
                              image_path=str(dest), lat=float(lat), lon=float(lon), observed_at=pipeline.parse_date(o.get("observed_on")),
                              status="pending", habitat=None, analysis={"demo": "public iNaturalist sample (research-grade)", "taxon": t.get("preferred_common_name")})
            db.add(obs); db.flush(); pipeline.extract_features(db, obs); created.append(obs.id)
            prog(0.12 + 0.4 * (i + 1) / max(len(results), 1), f"2/10 Features {i + 1}/{len(results)}")
    db.commit()
    step("features", ok=True, observations_created=len(created))
    # open-set protocol: withhold labels of a deterministic fraction of species so they are genuinely absent from the reference library
    prog(0.55, "3/10 Building reference library (withholding some species to test open-set detection)")
    demo_obs = db.query(Observation).filter(Observation.is_demo == True, Observation.source == "inaturalist", Observation.label.isnot(None)).all()  # noqa
    species = sorted({o.label for o in demo_obs})
    import hashlib
    held = {s for s in species if int(hashlib.md5(s.encode()).hexdigest(), 16) % 100 < cfg["holdout_fraction"] * 100}
    for o in demo_obs:
        if o.label in held:
            o.analysis = {**(o.analysis or {}), "withheld_truth": o.label}; o.label = None
    db.commit()
    step("holdout", species_total=len(species), species_withheld=len(held), withheld=sorted(held))
    prog(0.65, "4-6/10 Open-set analysis & similarity search")
    n = pipeline.classify(db); step("classify", observations_scored=n)
    prog(0.75, "7-8/10 Clustering unfamiliar patterns + dossiers")
    cl_res = run_clustering(db, progress=lambda p, m: None); step("cluster", **{k: v for k, v in cl_res.items() if k != "unclustered"})
    prog(0.88, "9/10 Weather context (up to 12 observations)")
    ok = 0
    for o in db.query(Observation).filter(Observation.is_demo == True, Observation.observed_at.isnot(None)).limit(12):  # noqa
        w = pipeline.attach_weather(db, o); ok += int(bool(w and w["available"]))
    step("weather", attached=ok)
    prog(0.95, "10/10 Generating scientific report")
    rep = build_report(db, "Discovery Expedition - Nilgiris public iNaturalist sample (DEMO DATA)")
    # held-out evaluation vs withheld iNaturalist identifications
    ev = []
    from app.models.tables import ClusterMember
    for cl_ in db.query(UnknownCluster).filter_by(status="active"):
        truths = []
        for m in db.query(ClusterMember).filter_by(cluster_id=cl_.id):
            o = db.get(Observation, m.observation_id); t = (o.analysis or {}).get("withheld_truth")
            truths.append(t or "(labelled in reference)")
        top, cnt = Counter(truths).most_common(1)[0]
        ev.append({"cluster": cl_.code, "size": len(truths), "dominant_withheld_taxon": top, "purity": cnt / len(truths)})
    rep["heldout_evaluation"] = {"note": "Withheld iNaturalist identifications were not used by the model; shown only to evaluate cluster purity.", "clusters": ev}
    r_ = InvestigationReport(title=rep["title"], kind="expedition", content=rep); db.add(r_); db.flush()
    p = settings.report_dir / f"report_{r_.id}.pdf"; expedition_pdf(p, rep); r_.pdf_path = str(p); db.commit()
    step("report", report_id=r_.id)
    return {"report_id": r_.id, "demo_label": "DEMO DATA - public iNaturalist sample, not field discoveries", "heldout_evaluation": ev}


@router.post("/demo/expedition", status_code=202)
def run_expedition(body: dict | None = None):
    b = body or {}
    return {"job_id": run_job("expedition", b, lambda s, j: expedition(s, j, b)), "label": "DEMO DATA"}
