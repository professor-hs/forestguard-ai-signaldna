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
| Acoustic Feature Extractor (`handcrafted-acoustic-v1`) | **Operational Baseline (Signal Processing)** | `librosa` MFCC (20) + delta, 64-band log-Mel, spectral stats, YIN pitch, onset/rhythm | Audio DNA fingerprinting & spectrogram generation | Verified on real iNaturalist WAV recordings & synthetic tests |
| Visual Feature Extractor (`handcrafted-visual-v1` / optional `resnet18-imagenet`) | **Operational Baseline / Pretrained** | OpenCV HSV+Sobel+LBP+spatial descriptor; optional `torchvision` ResNet-18 (ImageNet weights) | Visual DNA embedding & quality/occlusion/blur checks | Verified on real iNaturalist photos; ImageNet weights are not a validated local forest detector |
| Environmental Noise & Overlap Classifier | **Prototype / Heuristic** | Rule-based spectral heuristics (`noise_overlap.py`) | Separates `wind`, `rain`, `water`, `insects`, `human_activity`, `machinery`, `biological`, `unresolved`; multi-band overlap regions (no source separation) | Verified on real & synthetic recordings |
| Open-Set Prototype Recogniser + Late Fusion | **Operational Baseline** | Cosine prototype space + Youden's J LOO threshold calibration with `tau >= 0.15` floor (`novelty.py`) | Known / Unfamiliar / Noise / Ambiguous; missing-modality & conflict handling | Verified on real iNaturalist samples & `test_final_verification.py` |
| Supervised Audio/Image Classifiers | **Trainable Baseline** | `scikit-learn` MLP (128-64) or Logistic Regression with group-aware split (`train.py`) | Known-species classification on uploaded labelled datasets | Tested in isolated temp DB (`test_pipeline.py`) |
| Unsupervised Novelty Clustering | **Operational** | Fused cosine DBSCAN + UMAP/PCA 2D projection (`discovery.py`) | Dynamic `UNKNOWN-###` clusters + 15-section Discovery Dossiers | Verified in `test_pipeline.py` |
| Hierarchical Occupancy-Detection Model (`hierarchical-occ-det-v1`) | **Operational & Validated on Official Dataset** | Logistic occupancy `ψ(i,s,w)` + conditional detection `p(i,s,j)` + exact Bayesian posterior (`occupancy.py`) | Sampling-bias correction, CAL 5-fold site-grouped CV, independent BLIND inference | **Validated on official `PS2_THE_GHOST_POPULATION_Datasets_Final.zip`:** Brier `0.1047` vs raw `0.2920`, ROC-AUC `0.9288` |
| Field-Verification Optimiser | **Operational & Validated on Official Dataset** | Deterministic MILP via `scipy.optimize.milp` (`optimizer.py`) | Site selection under `Σ cost ≤ 30` and `≥ 2 sites/region` | **Validated on official dataset:** 26 sites selected, cost `30.0 / 30.0`, CENTRAL 7 / NORTH 10 / SOUTH 9 |
| Adaption AI (Adaptive Data + AutoScientist) | **Official SDK Integrated (Requires `ADAPTION_API_KEY`)** | `adaption==0.21.0` (`adaption_service.py`) | Biodiversity instruction/response dataset adaptation & LLM reasoning | Verified honest `CONNECT ADAPTION ACCOUNT` / HTTP 401 when key absent |
| Self-Supervised Bioacoustic Encoder (CLAP / Spectrogram CNN) | **Prototype / Pending** | Architecture supports pluggable encoders (`embeddings.backbone` + version isolation) | Deep learned audio embeddings | Not yet trained; explicitly documented as pending |

---

## C. Five-Test Verification Results

| Test | Input Used | Expected Result | Actual Result | Status | Evidence |
| --- | --- | --- | --- | --- | --- |
| **Test 1 — Unknown Biological Observation Detection** | Real licensed iNaturalist recordings (`Parus major`, `Turdus merula`, `Hyla` / `Scinax granulatus`) + synthetic controlled tests | Distinguish Known, Unfamiliar, Environmental Artefact, and `INSUFFICIENT VISUAL EVIDENCE` without forcing unknown signals into known classes | Real-data test caught a calibration edge case (`tau < 0` on 3 noisy samples); fixed with `tau >= 0.15` floor. Re-scored real held-out samples cleanly rejected false assignments (`unfamiliar` / `noise`). Synthetic controlled tests verified all 4 outcomes. | **PASS** | Live DB Obs #1–#10 + `test_final_verification.py` |
| **Test 2 — Multimodal Resilience** | Real iNaturalist audio-only (`Parus_major_421023948.wav`), image-only (`Turdus_merula_421345859.jpg`), conflicting pair (`Parus_major` audio + `Turdus_merula` photo) + synthetic agree/conflict/corrupt tests | Missing modality never treated as negative evidence; conflicts preserve both predictions & flag review; corrupt files fail gracefully | Fixed real bug where audio noise short-circuited before image fusion. Real audio-only (`missing=['image']`), image-only (`missing=['audio']`), and conflicting pair (`unfamiliar`, `novelty=0.992`) all handled honestly; synthetic agree/conflict/corrupt tests all passed. | **PASS** | Live DB Obs #7–#10 + `test_final_verification.py` |
| **Test 3 — Real Spectrograms & Novelty Clusters** | Real iNaturalist WAV recordings (`Parus_major_421023948.wav`, `Hyla_420641670.wav`) + DBSCAN clustering | Different recordings produce distinct PNG spectrograms; embeddings record backbone/version; clusters trace to members | Verified distinct SHA-256 hashes on generated PNG spectrograms from real recordings (`real_spectrograms_distinct: true`); DBSCAN clusters traceable to member IDs & PDF/JSON dossiers. | **PASS** | Live `/api/files/spectrogram/7` vs `/9` + `test_pipeline.py` |
| **Test 4 — Ghost Population & CAL/BLIND Integrity** | **Official archive:** `PS2_THE_GHOST_POPULATION_Datasets_Final.zip` | Ingest 6 CSVs, enforce CAL/BLIND isolation, zero-active-minute guardrail, regional trends, MILP `≤ 30` & `≥ 2/region` | **PASS on official dataset:** 120 sites (60 CAL / 60 BLIND, 0 overlap), 5,760 cleaned surveys, 57,600 cleaned detector outputs, 2,400 CAL reference rows; CAL 5-fold CV Brier `0.1047` (vs raw `0.2920`), ROC-AUC `0.9288`; MILP selected 26 sites at cost `30.0 / 30.0` (CENTRAL 7, NORTH 10, SOUTH 9). Leakage test passed (`ValueError`). | **PASS (OFFICIAL DATASET)** | Live `ghost_runs` #1 + `test_ghost_population.py` |
| **Test 5 — Full Live Application Execution** | Live FastAPI (`:8000`) + Vite (`:5173`) + public APIs | Backend & frontend start cleanly, Vite proxy routes `/api`, build passes with 0 errors, human review preserves model output | `tsc -b && vite build` passed (0 errors); `12 passed` in pytest; live HTTP 200 on `/api/health`, `/api/reviews`, `/api/ghost-population/overview`, iNaturalist, GBIF, Open-Meteo. | **PASS** | Live verification + `pytest tests -v` |

---

## D. Official Mission 02 Dataset Results (`PS2_THE_GHOST_POPULATION_Datasets_Final.zip`)

### Ingestion & Data Quality
- **Sites:** `120` (3 regions: `CENTRAL`, `NORTH`, `SOUTH`, 40 sites each)
- **Species:** `10` (`SP01`–`SP10`) · **Waves:** `W0`, `W1`, `W2`, `W3`
- **Surveys:** `5,864` raw → `5,760` cleaned (`104` duplicates, `129` invalid values, `active_minutes > scheduled_minutes` capped & reported)
- **Detector Outputs:** `58,637` raw → `57,600` cleaned (`4,702` missing values, `1,037` duplicates, `590` invalid records)
- **Habitat by Wave:** `492` raw → `480` cleaned (`12` duplicates, `15` invalid values)
- **Reference Occupancy:** `2,400` raw → `2,400` cleaned
- **CAL / BLIND Separation:** `60` CAL sites / `60` BLIND sites / `0` overlap (inferred from `reference_occupancy.csv` coverage; BLIND sites excluded from training and calibration)

### CAL 5-Fold Site-Grouped Cross-Validation Metrics
- **Hierarchical Occupancy-Detection Model:** Brier `0.1047`, Log Loss `0.3338`, ROC-AUC `0.9288`, Precision `0.8759`, Recall `0.8106`
- **Raw Detection Baseline:** Brier `0.2920`, Log Loss `1.2100`, ROC-AUC `0.8868`, Precision `1.0000`, Recall `0.0855`
- **Improvement vs Raw Baseline:** Brier `-0.1873`, Log Loss `-0.8762`, ROC-AUC `+0.0420`
- **Detection Submodel:** Brier `0.1686`, ROC-AUC `0.7126`, calibrated false-positive rate `0.0526`

### Ghost Population Ecological Findings
- **`SP03` (amphibian):** Flagged as **Likely genuine ecological decline** (`Δ occupancy = -0.1648`, `Δ raw = -0.0765`).
- **`SP10` (understory_bird):** Apparent raw detection drop (`-0.0276`) reversed after bias correction (`Δ occupancy = +0.0307`).
- **Regional deltas (W0 → W3):** `CENTRAL` (`Δ raw -0.0535`, `Δ occ -0.1009`), `NORTH` (`Δ raw -0.0705`, `Δ occ -0.0522`), `SOUTH` (`Δ raw +0.0240`, `Δ occ +0.0223`).

### Constrained MILP Field-Verification Output
- **Feasible:** `true` · **Total Cost:** `30.0 / 30.0` · **Remaining Budget:** `0.0`
- **Selected Sites:** `26` sites (`CENTRAL: 7`, `NORTH: 10`, `SOUTH: 9` — all `≥ 2` per region)
- **Total Priority:** `8.4984` · Top priority site: `SITE-015` (NORTH, BLIND, cost `2.0`, priority `0.4608`)

---

## E. Application Status
- **Backend:** Running on `http://127.0.0.1:8000` (Swagger UI: `http://127.0.0.1:8000/docs`)
- **Frontend:** Running on `http://127.0.0.1:5173` (22 routes, production bundle built cleanly)
- **Database:** SQLite WAL at `forestguard-ai/backend/signaldna.db` (populated with official Mission 02 run #1 and real iNaturalist verification observations)
- **Offline Core Mode:** Operational.

---

## F. Remaining Limitations
1. `ADAPTION_API_KEY` and `XENO_CANTO_API_KEY` are unset in local `.env` (both surfaces honestly report unconfigured/401 state without simulating success).
2. With only 3 real field samples per species in a handcrafted acoustic/visual space, open-set similarity is conservative (prevents false assignments, but requires larger local reference libraries or a pretrained bioacoustic encoder for high-recall known-species recognition in noisy field audio).
3. Deep self-supervised bioacoustic encoders (CLAP/spectrogram CNN), acoustic source separation, Grad-CAM visual heatmaps, and production RBAC authentication remain pending for post-hackathon hardening.
