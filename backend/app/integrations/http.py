"""Shared HTTP client: timeout, bounded retries, DB-backed caching, honest availability reporting."""
import hashlib
import json
import time
from datetime import datetime, timedelta
import httpx
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.tables import ExternalApiCache

HEADERS = {"User-Agent": "ForestGuardAI-SignalDNA/1.0 (OOTY HACKS 2026; research prototype)"}


def cached_get(db: Session, source: str, url: str, params: dict | None = None, ttl: int | None = None, use_cache=True) -> dict:
    """Returns {available, data, error, cached, source_url, status_code}. Never fabricates data."""
    params = {k: v for k, v in (params or {}).items() if v not in (None, "")}
    full = str(httpx.URL(url, params=params))
    safe_key = full
    for secret in ("key",):
        pass
    key = hashlib.sha256(full.encode()).hexdigest()
    ttl = settings.cache_ttl_seconds if ttl is None else ttl
    if use_cache:
        row = db.query(ExternalApiCache).filter_by(cache_key=key).first()
        if row and datetime.utcnow() - row.fetched_at < timedelta(seconds=ttl):
            return {"available": True, "data": row.payload, "cached": True, "source_url": _redact(full), "error": None, "status_code": 200}
    last_err, status = None, None
    for attempt in range(settings.http_retries + 1):
        try:
            with httpx.Client(timeout=settings.http_timeout, headers=HEADERS, follow_redirects=True) as c:
                r = c.get(url, params=params)
            status = r.status_code
            if r.status_code == 200:
                data = r.json()
                row = db.query(ExternalApiCache).filter_by(cache_key=key).first()
                if row: row.payload, row.fetched_at = data, datetime.utcnow()
                else: db.add(ExternalApiCache(cache_key=key, source=source, url=_redact(full), payload=data))
                db.commit()
                return {"available": True, "data": data, "cached": False, "source_url": _redact(full), "error": None, "status_code": 200}
            last_err = f"HTTP {r.status_code}: {r.text[:300]}"
            if r.status_code < 500 and r.status_code != 429:
                break
        except (httpx.HTTPError, json.JSONDecodeError) as e:
            last_err = f"{type(e).__name__}: {e}"
        time.sleep(0.5 * (attempt + 1))
    # serve stale cache if upstream is down, clearly flagged
    row = db.query(ExternalApiCache).filter_by(cache_key=key).first()
    if row:
        return {"available": True, "data": row.payload, "cached": True, "stale": True, "source_url": _redact(full),
                "error": f"Upstream unavailable ({last_err}); serving stale cache from {row.fetched_at.isoformat()}", "status_code": status}
    return {"available": False, "data": None, "cached": False, "source_url": _redact(full), "error": last_err, "status_code": status}


def _redact(url: str) -> str:
    import re
    return re.sub(r"([?&]key=)[^&]+", r"\1***", url)
