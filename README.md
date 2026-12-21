# ForestGuard AI – SignalDNA

**Discover the unknown. Decode the signal. Protect biodiversity.**

Built for **OOTY HACKS 2026 — Mission 02: Beyond the Canopy** and the **12th Hour Bonus Mission: The Uncharted Signal**.

SignalDNA is a scientifically responsible biodiversity intelligence platform that fingerprints acoustic, visual, ecological, and recurrence evidence, separates environmental noise from biological signals, detects unfamiliar observations via open-set recognition, clusters recurring unknown patterns into dynamic `UNKNOWN-###` candidates, generates downloadable PDF/JSON Discovery Dossiers, and integrates the official **Adaption AI** Python SDK (`adaption`) for Adaptive Data and AutoScientist training.

> **Scientific Integrity:** No cluster is ever presented as a confirmed new species. All unknown clusters are ranked as unconfirmed pattern candidates for specialist review, and all demo records carry an explicit **DEMO DATA** label.

---

## Prerequisites

- **Python 3.11+** (tested on Python 3.13.7)
- **Node.js 20+** and **npm 10+** (tested on Node v24.11.1, npm 11.6.2)

---

## Installation

### 1. Environment variables

Copy `.env.example` to `.env` in `forestguard-ai/`:

```powershell
Copy-Item forestguard-ai\.env.example forestguard-ai\.env
```

Environment variables (placeholders only — never commit `.env` or place keys in frontend code):

| Variable | Required | Purpose |
| --- | --- | --- |
| `ADAPTION_API_KEY` | For Adaption AI | Official Adaption Labs API key (Adaptive Data + AutoScientist) |
| `XENO_CANTO_API_KEY` | For Xeno-canto v3 | Official Xeno-canto API v3 key |
| `IMAGE_BACKBONE` | Optional | `handcrafted` (default, offline) or `resnet18` (pretrained ImageNet weights) |
| `DATABASE_URL` | Optional | Defaults to `sqlite:///./signaldna.db`; PostgreSQL-compatible schema |
| `CORS_ORIGINS` | Optional | Comma-separated allowed origins (default `http://localhost:5173,http://127.0.0.1:5173`) |
| `W_NOVELTY`, `W_RECURRENCE`, `W_RELIABILITY` | Optional | Discovery priority weights (default `0.4`, `0.35`, `0.25`) |
| `DBSCAN_EPS`, `DBSCAN_MIN_SAMPLES` | Optional | Clustering parameters (default `0.35`, `2`) |

### 2. Backend

```powershell
cd forestguard-ai\backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
# Optional for pretrained ResNet-18 image embeddings:
# .venv\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
```

### 3. Frontend

```powershell
cd forestguard-ai\frontend
npm install
```

---

## Running the Application

### Start Backend (FastAPI + Uvicorn)

```powershell
cd forestguard-ai\backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- Backend API: `http://127.0.0.1:8000`
- Interactive OpenAPI / Swagger Docs: `http://127.0.0.1:8000/docs`
- SQLite Database: `forestguard-ai/backend/signaldna.db`

### Start Frontend (Vite + React)

```powershell
cd forestguard-ai\frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

- Frontend UI: `http://127.0.0.1:5173`

---

## How to Train Models

1. Upload labelled observations via **Audio Laboratory**, **Image Laboratory**, or batch **Dataset Studio** (with CSV/JSON metadata).
2. Open **Model Training** in the sidebar, pick Audio or Image classifier, algorithm (`MLP` or `Logistic Regression`), epochs, and feature-space augmentation.
3. Training runs in a background job using a **group-aware train/val/test split** (by recording/observation group to prevent data leakage).
4. Inspect held-out accuracy, precision, recall, F1, and the confusion matrix in **Model Evaluation**, or download the `.joblib` artifact.
5. Use **Incremental Learning** to add newly verified species labels; prototypes are updated with a full replay buffer and leave-one-out accuracy is compared before and after.

---

## External Public APIs

Implemented server-side in `backend/app/integrations/clients.py` with timeouts, retries, DB-backed caching (`external_api_cache`), attribution, and honest error reporting:

- **iNaturalist** (`/api/integrations/inaturalist`): licensed observations, taxonomy, coordinates, photos.
- **GBIF** (`/api/integrations/gbif`): `/species/match`, `/species/search`, `/occurrence/search`.
- **Xeno-canto** (`/api/integrations/xenocanto`): bird recordings (requires `XENO_CANTO_API_KEY`).
- **Open-Meteo** (`/api/integrations/weather`): temperature, humidity, precipitation, wind speed, weather code.

Run live connection tests on the **API Integrations** page (`GET /api/integrations/status`).

---

## Adaption AI Integration

Implemented in `backend/app/integrations/adaption_service.py` and `backend/app/api/adaption.py` using the official `adaption` Python SDK (`adaption>=0.21.0`):

1. Set `ADAPTION_API_KEY` in `forestguard-ai/.env` and restart the backend. (Without it, the **Adaption AI** page honestly displays `CONNECT ADAPTION ACCOUNT`.)
2. **Prepare & Import Dataset**: converts stored observations, dossiers, and GBIF references into an instruction/response CSV with provenance tags and uploads via `client.datasets.upload_file()`.
3. **Adaptive Data**: runs `client.datasets.run()` (and optional `client.datasets.augment()`), polls `get_status()`, retrieves before/after quality via `get_evaluation()`, and downloads via `download()`.
4. **AutoScientist**: lists supported models via `client.autoscientist.list_models()`, launches runs via `client.autoscientist.create()`, polls `get()`, and downloads completed checkpoints via `download()` into the SignalDNA `model_registry`.

---

## Running Tests

```powershell
cd forestguard-ai\backend
.venv\Scripts\python.exe -m pytest tests -v
```

---

## Mission 02 — The Ghost Population (Offline-First)

Integrated directly into ForestGuard AI — SignalDNA under **The Ghost Population** sidebar view and `/api/ghost-population/*` endpoints:

- **Ingestion & Data Quality:** Upload the supplementary dataset ZIP or all 6 CSVs (`sites.csv`, `species.csv`, `surveys.csv`, `detector_outputs.csv`, `habitat_by_wave.csv`, `reference_occupancy.csv`). Raw files are preserved untouched; whitespace, casing, duplicates, invalid scores, and zero-active-minute surveys are logged in a Data-Quality Report.
- **Strict CAL/BLIND Separation:** Labelled CAL sites are isolated from BLIND sites; any BLIND site entering training raises a `ValueError`.
- **Hierarchical Occupancy-Detection Model:** Estimates ecological occupancy `ψ(i,s,w)` and conditional detection `p(i,s,j)` with Bayesian posterior updates across repeated surveys, site-grouped K-fold CV on CAL, and comparison against raw-detection baselines.
- **Ghost Trend & Regional Analysis:** Classifies trends across `W0`–`W3` and `CENTRAL`/`NORTH`/`SOUTH` into 7 scientific categories distinguishing genuine ecological change from reduced coverage or sensor reliability drops.
- **Constrained MILP Field-Verification Planner:** Uses `scipy.optimize.milp` to maximise investigation priority subject to `Σ(audit_cost_i * x_i) ≤ 30` and `≥ 2` sites per region, with auditable manual overrides.
- **Detailed Docs:** [GHOST_POPULATION.md](docs/GHOST_POPULATION.md), [OCCUPANCY_MODEL.md](docs/OCCUPANCY_MODEL.md), [DATASET_SCHEMA.md](docs/DATASET_SCHEMA.md), [FIELD_VERIFICATION.md](docs/FIELD_VERIFICATION.md).

