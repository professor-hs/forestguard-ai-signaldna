import time
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.db import get_db
from app.models.tables import Species, TaxonomicReference, Observation
from app.integrations import clients as c

router = APIRouter()

SOURCING_GUIDE = [
    {"source": "iNaturalist", "use": "Licensed photos + research-grade IDs for image reference libraries", "terms": "Use only photos whose licence permits reuse (cc0, cc-by, cc-by-nc...). Keep attribution + URL. Respect API rate limits (~60 req/min).", "url": "https://www.inaturalist.org/pages/api+recommended+practices"},
    {"source": "GBIF", "use": "Taxonomy backbone, occurrence records (coordinates, dates)", "terms": "Each dataset has its own licence (CC0/CC BY/CC BY-NC); cite the dataset/DOI.", "url": "https://www.gbif.org/terms"},
    {"source": "Xeno-canto", "use": "Bird recordings for acoustic reference libraries", "terms": "API v3 needs a key (XENO_CANTO_API_KEY). Every recording has its own Creative Commons licence; do not redistribute against licence.", "url": "https://xeno-canto.org/explore/api"},
    {"source": "Open-Meteo", "use": "Weather context for observation date/location", "terms": "CC BY 4.0, free for non-commercial use.", "url": "https://open-meteo.com/en/terms"},
    {"source": "User uploads / team datasets", "use": "Field recordings and labelled data supplied by the team", "terms": "Record licence and source at upload; only upload data you are entitled to use.", "url": None},
]


@router.get("/integrations/status")
def integrations_status(db: Session = Depends(get_db)):
    """Live connection tests (cache bypassed)."""
    tests = {
        "inaturalist": lambda: c.cached_get(db, "inaturalist", f"{c.INAT}/observations", {"per_page": 1}, use_cache=False),
        "gbif": lambda: c.cached_get(db, "gbif", f"{c.GBIF}/species/match", {"name": "Panthera tigris"}, use_cache=False),
        "xeno-canto": lambda: c.cached_get(db, "xeno-canto", c.XC, {"query": "gen:parus sp:major", "key": settings.xeno_canto_api_key or None}, use_cache=False),
        "open-meteo": lambda: c.cached_get(db, "open-meteo", c.OM_FORECAST, {"latitude": 11.41, "longitude": 76.70, "current": "temperature_2m"}, use_cache=False),
    }
    out = {}
    for name, fn in tests.items():
        t0 = time.time(); r = fn()
        out[name] = {"available": r["available"], "latency_ms": int((time.time() - t0) * 1000), "status_code": r.get("status_code"),
                     "error": r["error"], "source_url": r["source_url"], "attribution": c.ATTRIBUTION[name],
                     "requires_key": name == "xeno-canto", "key_configured": bool(settings.xeno_canto_api_key) if name == "xeno-canto" else None}
    out["adaption"] = {"available": bool(settings.adaption_api_key), "note": "see /api/adaption/status"}
    return {"checked_at": datetime.utcnow().isoformat(), "services": out}


@router.get("/integrations/sourcing-guide")
def sourcing_guide():
    return SOURCING_GUIDE


@router.get("/integrations/inaturalist")
def inat(taxon: str | None = None, lat: float | None = None, lng: float | None = None, radius_km: float | None = None,
         d1: str | None = None, d2: str | None = None, per_page: int = Query(20, le=100), page: int = 1,
         licensed_only: bool = False, db: Session = Depends(get_db)):
    return c.inat_observations(db, taxon, lat, lng, radius_km, d1, d2, per_page, page, licensed_only=licensed_only)


@router.get("/integrations/gbif")
def gbif(name: str | None = None, q: str | None = None, occurrences_for: str | None = None, country: str | None = None,
         limit: int = Query(20, le=100), db: Session = Depends(get_db)):
    if not (name or q or occurrences_for): raise HTTPException(422, "Provide name (match), q (search) or occurrences_for")
    out = {}
    if name: out["match"] = c.gbif_match(db, name)
    if q: out["search"] = c.gbif_species_search(db, q, limit)
    if occurrences_for: out["occurrences"] = c.gbif_occurrences(db, occurrences_for, country, limit)
    out["attribution"] = c.ATTRIBUTION["gbif"]
    return out


@router.get("/integrations/xenocanto")
def xeno(query: str, page: int = 1, db: Session = Depends(get_db)):
    return c.xeno_canto(db, query, page)


@router.get("/integrations/weather")
def weather(lat: float = Query(..., ge=-90, le=90), lon: float = Query(..., ge=-180, le=180), when: str | None = None, db: Session = Depends(get_db)):
    from app.services.pipeline import parse_date
    return c.get_weather(db, lat, lon, parse_date(when))


# ------------------------------------------------------------------ species
@router.get("/species")
def list_species(db: Session = Depends(get_db)):
    counts = dict(db.query(Observation.label, func.count()).filter(Observation.label.isnot(None)).group_by(Observation.label).all())
    pred = dict(db.query(Observation.predicted_species, func.count()).filter(Observation.predicted_species.isnot(None)).group_by(Observation.predicted_species).all())
    reg = {s.scientific_name: s for s in db.query(Species).all()}
    names = sorted(set(counts) | set(pred) | set(reg))
    return [{"scientific_name": n, "labelled_observations": counts.get(n, 0), "predicted_observations": pred.get(n, 0),
             "id": reg[n].id if n in reg else None, "taxonomy": reg[n].taxonomy if n in reg else None} for n in names]


@router.get("/species/search")
def species_search(q: str, limit: int = Query(15, le=50), db: Session = Depends(get_db)):
    return c.gbif_species_search(db, q, limit)


@router.get("/species/{sid}")
def species_detail(sid: str, db: Session = Depends(get_db)):
    """sid = numeric species id or scientific name. Pulls the GBIF backbone match and stores it with source reference."""
    sp = db.get(Species, int(sid)) if sid.isdigit() else db.query(Species).filter_by(scientific_name=sid).first()
    name = sp.scientific_name if sp else sid
    if not sp:
        if not db.query(Observation).filter((Observation.label == name) | (Observation.predicted_species == name)).first():
            raise HTTPException(404, "Species not present in this platform")
    m = c.gbif_match(db, name)
    if m["available"] and m["data"].get("usageKey"):
        d = m["data"]
        tax = {k: d.get(k) for k in ("kingdom", "phylum", "class", "order", "family", "genus", "species", "rank", "status", "confidence")}
        if not sp:
            sp = Species(scientific_name=name); db.add(sp); db.flush()
        sp.gbif_key, sp.taxonomy, sp.common_name = d["usageKey"], tax, sp.common_name
        db.add(TaxonomicReference(species_id=sp.id, source="gbif", source_url=m["source_url"], payload=d)); db.commit()
    obs = db.query(Observation).filter((Observation.label == name) | (Observation.predicted_species == name)).limit(50).all()
    from app.api.common import obs_dict
    return {"scientific_name": name, "species_id": sp.id if sp else None, "taxonomy": sp.taxonomy if sp else None,
            "gbif": {"available": m["available"], "error": m["error"], "source_url": m["source_url"], "attribution": c.ATTRIBUTION["gbif"]},
            "observations": [obs_dict(o) for o in obs]}
