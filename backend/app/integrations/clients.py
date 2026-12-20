"""iNaturalist, GBIF, Xeno-canto, Open-Meteo clients (server-side only)."""
from datetime import datetime, timedelta
from app.core.config import settings
from app.integrations.http import cached_get

INAT = "https://api.inaturalist.org/v1"
GBIF = "https://api.gbif.org/v1"
XC = "https://xeno-canto.org/api/3/recordings"
OM_FORECAST = "https://api.open-meteo.com/v1/forecast"
OM_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"

ATTRIBUTION = {
    "inaturalist": "Data from iNaturalist (https://www.inaturalist.org); each photo carries its own licence.",
    "gbif": "Data from GBIF (https://www.gbif.org); individual datasets carry their own licences/citations.",
    "xeno-canto": "Recordings from xeno-canto.org; each recording is under its own Creative Commons licence.",
    "open-meteo": "Weather data by Open-Meteo.com (CC BY 4.0).",
}


def inat_observations(db, taxon_name=None, lat=None, lng=None, radius_km=None, d1=None, d2=None, per_page=30, page=1,
                      quality_grade="research", licensed_only=False):
    p = {"taxon_name": taxon_name, "lat": lat, "lng": lng, "radius": radius_km, "d1": d1, "d2": d2, "per_page": per_page,
         "page": page, "quality_grade": quality_grade, "photos": "true", "order_by": "observed_on"}
    if licensed_only: p["photo_license"] = "cc0,cc-by,cc-by-nc,cc-by-sa,cc-by-nc-sa"
    r = cached_get(db, "inaturalist", f"{INAT}/observations", p)
    r["attribution"] = ATTRIBUTION["inaturalist"]
    if r["available"]:
        res = []
        for o in r["data"].get("results", []):
            t = o.get("taxon") or {}
            loc = o.get("location")
            lat_, lon_ = (loc.split(",") if loc else (None, None))
            ph = (o.get("photos") or [{}])[0]
            res.append({"id": o["id"], "species": t.get("name"), "common_name": t.get("preferred_common_name"), "rank": t.get("rank"),
                        "iconic_taxon": t.get("iconic_taxon_name"), "observed_on": o.get("observed_on"),
                        "lat": float(lat_) if lat_ else None, "lon": float(lon_) if lon_ else None,
                        "quality_grade": o.get("quality_grade"), "photo_url": (ph.get("url") or "").replace("square", "medium") or None,
                        "photo_license": ph.get("license_code"), "photo_attribution": ph.get("attribution"),
                        "url": o.get("uri"), "user": (o.get("user") or {}).get("login"),
                        "positional_accuracy": o.get("positional_accuracy"), "obscured": o.get("obscured")})
        r["results"], r["total"] = res, r["data"].get("total_results")
        r.pop("data")
    return r


def gbif_match(db, name):
    r = cached_get(db, "gbif", f"{GBIF}/species/match", {"name": name, "verbose": "false"}); r["attribution"] = ATTRIBUTION["gbif"]; return r


def gbif_species_search(db, q, limit=20):
    r = cached_get(db, "gbif", f"{GBIF}/species/search", {"q": q, "limit": limit}); r["attribution"] = ATTRIBUTION["gbif"]; return r


def gbif_occurrences(db, scientific_name=None, country=None, limit=30, offset=0):
    r = cached_get(db, "gbif", f"{GBIF}/occurrence/search", {"scientificName": scientific_name, "country": country,
                   "hasCoordinate": "true", "limit": limit, "offset": offset}); r["attribution"] = ATTRIBUTION["gbif"]; return r


def xeno_canto(db, query, page=1):
    """Xeno-canto API v3 requires an API key (XENO_CANTO_API_KEY). Without one the upstream error is surfaced verbatim."""
    r = cached_get(db, "xeno-canto", XC, {"query": query, "page": page, "key": settings.xeno_canto_api_key or None})
    r["attribution"] = ATTRIBUTION["xeno-canto"]; r["key_configured"] = bool(settings.xeno_canto_api_key)
    if not settings.xeno_canto_api_key and not r["available"]:
        r["error"] = f"Xeno-canto requires an API key (set XENO_CANTO_API_KEY). Upstream said: {r['error']}"
    if r["available"]:
        d = r["data"]
        r["results"] = [{"id": x.get("id"), "species": f"{x.get('gen', '')} {x.get('sp', '')}".strip(), "common_name": x.get("en"),
                         "quality": x.get("q"), "country": x.get("cnt"), "location": x.get("loc"),
                         "lat": float(x["lat"]) if x.get("lat") not in (None, "") else None,
                         "lon": float(x["lon"]) if x.get("lon") not in (None, "") else None,
                         "date": x.get("date"), "type": x.get("type"), "recordist": x.get("rec"), "license": x.get("lic"),
                         "url": x.get("url"), "audio_url": x.get("file"), "length": x.get("length")} for x in d.get("recordings", [])]
        r["total"] = d.get("numRecordings")
        r.pop("data")
    return r


def get_weather(db, lat, lon, when: datetime | None):
    hourly = "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,weather_code"
    when = when or datetime.utcnow()
    recent = (datetime.utcnow() - when) < timedelta(days=5)
    if recent and when <= datetime.utcnow() + timedelta(days=7):
        r = cached_get(db, "open-meteo", OM_FORECAST, {"latitude": lat, "longitude": lon, "hourly": hourly, "past_days": 5, "forecast_days": 1, "timezone": "UTC"})
    else:
        d = when.strftime("%Y-%m-%d")
        r = cached_get(db, "open-meteo", OM_ARCHIVE, {"latitude": lat, "longitude": lon, "hourly": hourly, "start_date": d, "end_date": d, "timezone": "UTC"})
    r["attribution"] = ATTRIBUTION["open-meteo"]
    if r["available"]:
        h = r["data"].get("hourly", {}); times = h.get("time", [])
        if not times:
            r["available"], r["error"] = False, "No hourly data returned"; return r
        target = when.strftime("%Y-%m-%dT%H:00")
        i = times.index(target) if target in times else min(range(len(times)), key=lambda k: abs(datetime.fromisoformat(times[k]) - when))
        r["data"] = {"time": times[i], "temperature_c": h["temperature_2m"][i], "relative_humidity_pct": h["relative_humidity_2m"][i],
                     "precipitation_mm": h["precipitation"][i], "wind_speed_kmh": h["wind_speed_10m"][i], "weather_code": h["weather_code"][i]}
    return r
