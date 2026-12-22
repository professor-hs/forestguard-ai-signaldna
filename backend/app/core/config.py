"""Central configuration. Secrets come from environment variables only."""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]          # backend/
ROOT_DIR = BASE_DIR.parent                               # forestguard-ai/
load_dotenv(ROOT_DIR / ".env")
load_dotenv(BASE_DIR / ".env")


class Settings:
    app_name = "ForestGuard AI - SignalDNA"
    _on_vercel = bool(os.getenv("VERCEL"))
    _data_root = Path("/tmp/forestguard") if _on_vercel else BASE_DIR
    database_url = os.getenv("DATABASE_URL", f"sqlite:///{(_data_root / 'signaldna.db').as_posix()}")
    upload_dir = Path(os.getenv("UPLOAD_DIR", _data_root / "uploads"))
    model_dir = Path(os.getenv("MODEL_DIR", _data_root / "model_store"))
    report_dir = Path(os.getenv("REPORT_DIR", _data_root / "reports_out"))
    max_upload_mb = int(os.getenv("MAX_UPLOAD_MB", "60"))
    cors_origins = ["*"] if _on_vercel else [o.strip() for o in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]
    xeno_canto_api_key = os.getenv("XENO_CANTO_API_KEY", "")
    adaption_api_key = os.getenv("ADAPTION_API_KEY", "")
    http_timeout = float(os.getenv("HTTP_TIMEOUT", "15"))
    http_retries = int(os.getenv("HTTP_RETRIES", "2"))
    cache_ttl_seconds = int(os.getenv("CACHE_TTL_SECONDS", "3600"))
    sample_rate = 16000
    # Priority = w_novelty*novelty + w_recurrence*recurrence + w_reliability*reliability
    priority_weights = {
        "novelty": float(os.getenv("W_NOVELTY", "0.4")),
        "recurrence": float(os.getenv("W_RECURRENCE", "0.35")),
        "reliability": float(os.getenv("W_RELIABILITY", "0.25")),
    }
    dbscan_eps = float(os.getenv("DBSCAN_EPS", "0.35"))      # cosine distance
    dbscan_min_samples = int(os.getenv("DBSCAN_MIN_SAMPLES", "2"))
    mask_sensitive_coords = os.getenv("MASK_SENSITIVE_COORDS", "false").lower() == "true"
    allowed_audio = {".wav", ".mp3", ".flac"}
    allowed_image = {".jpg", ".jpeg", ".png"}
    allowed_meta = {".csv", ".json"}


settings = Settings()
for d in (settings.upload_dir, settings.model_dir, settings.report_dir,
          settings.upload_dir / "derived", settings.model_dir / "adaption"):
    d.mkdir(parents=True, exist_ok=True)
