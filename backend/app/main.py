import logging
from contextlib import asynccontextmanager
try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.core.config import settings
from app.database.db import init_db
from app.api import observations, datasets, ai, training, discoveries, integrations, adaption, reports, nodes, operations, ghost_population

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan,
              description="SignalDNA biological signature fingerprinting, open-set discovery and dossiers. "
                          "Clusters are unconfirmed pattern candidates, never verified new species.")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

for r in (observations.router, datasets.router, ai.router, training.router, discoveries.router, integrations.router, adaption.router, reports.router, nodes.router, operations.router, ghost_population.router):
    app.include_router(r, prefix="/api")


@app.exception_handler(Exception)
async def unhandled(_, exc):
    logging.exception("Unhandled error")
    return JSONResponse(status_code=500, content={"detail": f"{type(exc).__name__}: {exc}"})
