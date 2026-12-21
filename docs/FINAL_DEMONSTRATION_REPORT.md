# ForestGuard AI — SignalDNA: Final Demonstration & Verification Report

Date: 2026-12-22  
Repository: https://github.com/professor-hs/forestguard-ai-signaldna

---

## A. Environment
- **Operating System:** Windows (PowerShell 5.1)
- **Python:** 3.13.7 (`.venv` in `forestguard-ai/backend/.venv`)
- **Node.js / npm:** v24.11.1 / 11.6.2
- **Backend Stack:** FastAPI, Uvicorn, SQLAlchemy, Pydantic, librosa, soundfile, OpenCV (`opencv-python-headless`), Pillow, scikit-learn, SciPy (`scipy.optimize.milp`), UMAP, ReportLab, PyTorch `2.16.0+cpu` + torchvision, `adaption==0.21.0`, `truststore`, pytest.
- **Frontend Stack:** React 19, TypeScript, Vite 8, Tailwind CSS v4, React Router 7, Recharts, Leaflet + OpenStreetMap, Lucide Icons.
- **Database:** SQLite (WAL mode, `forestguard-ai/backend/signaldna.db`), PostgreSQL-compatible SQLAlchemy schema (24+ tables).

---

## B. Model Inventory (Honest Status Classification)

| Model / Component | Type / Status | Source & Version | Supported Task | Validation Status |
| --- | --- | --- | --- | --- |
| Acoustic Feature Extractor (`handcrafted-acoustic-v1`) | **Operational Baseline (Signal Processing)** | `librosa` MFCC (20) + delta, 64-band log-Mel, spectral stats, YIN pitch, onset/rhythm | Audio DNA fingerprinting & spectrogram generation | Verified in automated & live tests |
| Visual Feature Extractor (`handcrafted-visual-v1` / optional `resnet18-imagenet`) | **Operational Baseline / Pretrained** | OpenCV HSV+Sobel+LBP+spatial descriptor; optional `torchvision` ResNet-18 (ImageNet weights) | Visual DNA embedding & quality/occlusion/blur checks | Verified; ImageNet weights are general-purpose, NOT a validated local forest detector |
| Environmental Noise & Overlap Classifier | **Prototype / Heuristic** | Rule-based spectral heuristics (`noise_overlap.py`) | Separates `wind`, `rain`, `water`, `insects`, `human_activity`, `machinery`, `biological`, `unresolved`; multi-band overlap regions (no source separation) | Verified on synthetic broadband & tonal signals |
| Open-Set Prototype Recogniser + Late Fusion | **Operational Baseline** | Cosine prototype space + Youden's J LOO threshold calibration (`novelty.py`) | Known / Unfamiliar / Noise / Ambiguous; missing-modality & conflict handling | Verified in `test_final_verification.py` and `test_pipeline.py` |
| Supervised Audio/Image Classifiers | **Trainable Baseline (Untrained until user supplies data)** | `scikit-learn` MLP (128-64) or Logistic Regression with group-aware split (`train.py`) | Known-species classification on uploaded labelled datasets | Tested in isolated temp DB (`test_pipeline.py`); production DB starts clean with 0 fake weights |
| Unsupervised Novelty Clustering | **Operational** | Fused cosine DBSCAN + UMAP/PCA 2D projection (`discovery.py`) | Dynamic `UNKNOWN-###` clusters + 15-section Discovery Dossiers | Verified in `test_pipeline.py` |
| Hierarchical Occupancy-Detection Model (`hierarchical-occ-det-v1`) | **Operational (Mission 02)** | Alternating logistic occupancy `ψ(i,s,w)` + conditional detection `p(i,s,j)` + exact Bayesian posterior (`occupancy.py`) | Sampling-bias correction, CAL site-grouped CV, independent BLIND inference | Verified in `test_ghost_population.py` (awaiting official ZIP for real dataset metrics) |
| Field-Verification Optimiser | **Operational (Mission 02)** | Deterministic MILP via `scipy.optimize.milp` (`optimizer.py`) | Site selection under `Σ cost ≤ 30` and `≥ 2 sites/region` | Verified in `test_ghost_population.py` |
| Adaption AI (Adaptive Data + AutoScientist) | **Official SDK Integrated (Requires `ADAPTION_API_KEY`)** | `adaption==0.21.0` (`adaption_service.py`) | Biodiversity instruction/response dataset adaptation & LLM reasoning | Verified honest `CONNECT ADAPTION ACCOUNT` / HTTP 401 when key absent |
| Self-Supervised Bioacoustic Encoder (CLAP / Spectrogram CNN) | **Prototype / Pending** | Architecture supports pluggable encoders (`embeddings.backbone` + version isolation) | Deep learned audio embeddings | Not yet trained; explicitly documented as pending |

---

## C. Five-Test Verification Results

| Test | Input Used | Expected Result | Actual Result | Status | Evidence |
| --- | --- | --- | --- | --- | --- |
| **Test 1 — Unknown Biological Observation Detection** | Synthetic labelled species (`Synth alpha`, `Synth beta`, `Testus alpha/beta`), unseen spectral pattern, broadband noise, blurred image | Distinguish Known, Unfamiliar, Environmental Artefact, and `INSUFFICIENT VISUAL EVIDENCE` | All 4 outcomes accurately separated; unfamiliar signals dynamically clustered into `UNKNOWN-001` without inventing species names | **PASS (synthetic fixtures)** | `test_pipeline.py`, `test_final_verification.py` |
| **Test 2 — Multimodal Resilience** | Audio-only, image-only, agreeing audio+image, conflicting audio+image, corrupted WAV/PNG | Missing modality never penalised; conflict preserves both predictions, flags `ambiguous`, triggers review; corrupt files fail gracefully | Fixed real bug where audio noise short-circuited before image fusion; all 4 scenarios + corrupt inputs passed | **PASS** | `test_final_verification.py::test_multimodal_resilience_conflict_spectrograms_plausibility_and_review` |
| **Test 3 — Real Spectrograms & Novelty Clusters** | Distinct WAV recordings + DBSCAN clustering | Different recordings produce different spectrogram PNGs; embeddings record backbone/version; clusters trace to members | Verified distinct SHA-256 hashes on generated PNG spectrograms; DBSCAN clusters traceable to member IDs & PDF/JSON dossiers | **PASS** | `test_final_verification.py`, `test_pipeline.py` |
| **Test 4 — Ghost Population & CAL/BLIND Integrity** | Official archive `PS2_THE_GHOST_POPULATION_Datasets_Final.zip` vs synthetic 6-CSV ZIP fixture | Ingest 6 CSVs, enforce CAL/BLIND isolation, zero-active-minute guardrail, regional trends, MILP `≤30` & `≥2/region` | **Official ZIP:** `BLOCKED` (file not present in workspace). **Pipeline & Constraints:** `PASS` on 18-site synthetic 6-CSV ZIP (CAL/BLIND leakage raises `ValueError`; MILP enforces `≤30` and `≥2/region`) | **PARTIAL / BLOCKED ON OFFICIAL ZIP** | `test_ghost_population.py` (3/3 passed) |
| **Test 5 — Full Live Application Execution** | Live FastAPI (`:8000`) + Vite (`:5173`) + public APIs | Backend & frontend start cleanly, Vite proxy routes `/api`, build passes with 0 errors, human review preserves model output | `tsc -b && vite build` passed (0 errors); `12 passed` in pytest; live HTTP 200 on `/api/health`, `/api/reviews`, `/api/ghost-population/overview`, iNaturalist, GBIF, Open-Meteo | **PASS** | Live verification + `pytest tests -v` |

---

## D. Dataset Results
- **Official `PS2_THE_GHOST_POPULATION_Datasets_Final.zip`:** Not present in `c:\Users\HP\Downloads\OOTY`. Production database (`signaldna.db`) contains 0 ingested Ghost Population records until the user uploads the ZIP via `http://127.0.0.1:5173/ghost-population` or `POST /api/ghost-population/ingest`.
- **Public Biodiversity APIs (Live Tested):** iNaturalist (HTTP 200), GBIF (HTTP 200), Open-Meteo (HTTP 200), Xeno-canto (HTTP 401 without `XENO_CANTO_API_KEY`).

---

## E. Application Status
- **Backend:** Running on `http://127.0.0.1:8000` (Swagger UI: `http://127.0.0.1:8000/docs`)
- **Frontend:** Running on `http://127.0.0.1:5173` (22 routes, production bundle built cleanly)
- **Database:** SQLite WAL at `forestguard-ai/backend/signaldna.db`
- **Offline Core Mode:** Operational (ingestion, audio/image fingerprinting, open-set recognition, clustering, ecological plausibility, reviews, Ghost Population occupancy & MILP optimization all run 100% offline).

---

## F. Remaining Limitations
1. Official `PS2_THE_GHOST_POPULATION_Datasets_Final.zip` must be uploaded by the user to generate real Mission 02 dataset metrics and site selections.
2. `ADAPTION_API_KEY` and `XENO_CANTO_API_KEY` are unset in local `.env` (both surfaces honestly report unconfigured/401 state without simulating success).
3. Deep self-supervised bioacoustic encoders (CLAP/spectrogram CNN), acoustic source separation, Grad-CAM visual heatmaps, and production RBAC authentication remain pending for post-hackathon hardening.
