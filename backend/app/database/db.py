from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker
from app.core.config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args, future=True)

if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _pragma(conn, _):
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=10000")
        cur.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    from sqlalchemy import inspect, text
    from app.models import tables  # noqa: F401
    Base.metadata.create_all(engine)
    # Lightweight idempotent column upgrades for existing SQLite databases
    if settings.database_url.startswith("sqlite"):
        insp = inspect(engine)
        cols = {c["name"] for c in insp.get_columns("model_registry")}
        with engine.begin() as conn:
            for name, ddl in [
                ("is_active", "BOOLEAN DEFAULT 0"),
                ("approved_by", "VARCHAR(120)"),
                ("approved_at", "DATETIME"),
                ("artifact_sha256", "VARCHAR(64)"),
            ]:
                if name not in cols:
                    conn.execute(text(f"ALTER TABLE model_registry ADD COLUMN {name} {ddl}"))
