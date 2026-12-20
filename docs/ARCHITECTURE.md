# System Architecture — ForestGuard AI (SignalDNA)

## Layered Architecture
1. **Edge / Sensor Layer (`firmware/esp32_cam_node/`)**
   - ESP32/ESP32-CAM-class prototype nodes arranged in a configurable logical hexagonal topology (default 100 m camera nodes, 300 m low-impact lighting/service nodes — planning assumptions subject to site survey).
   - Low-power monitoring on PIR motion, ultrasonic proximity, and sound-level sensors; policy-gated camera wake with battery reserve (>20%), hourly wake cap, manual shutdown override, and offline event buffering.
2. **Backend API & Persistence (`backend/app/`)**
   - FastAPI REST API with CORS, input validation, upload size/type checks, and background job threads (`TrainingJob`).
   - SQLAlchemy ORM targeting SQLite (WAL mode) locally and PostgreSQL in production.
   - Server-side integrations (`app/integrations/`) for iNaturalist, GBIF, Xeno-canto, Open-Meteo (with DB cache, retries, attribution, and Windows `truststore`), plus the official `adaption` Python SDK.
3. **ML & SignalDNA Engine (`backend/app/ml/`)**
   - **Audio DNA:** 16 kHz mono resampling, MFCC + delta, 64-band log-Mel spectrogram, spectral descriptors, YIN pitch, onset/rhythm, quality/clipping/SNR, noise heuristics, multi-band overlap inspection.
   - **Visual DNA:** Validation, 224px resize, Laplacian blur, brightness, obstruction proxy, handcrafted visual descriptor or optional ResNet-18 embeddings.
   - **Open-Set & Clustering:** Z-score + L2 normalised per-modality spaces, class prototypes, Youden's J LOO threshold calibration, modality-aware late fusion, fused cosine DBSCAN, UMAP/PCA 2D projection, priority scoring, and 15-section Discovery Dossiers.
   - **Governance:** Group-aware (leakage-safe) train/val/test splits, human approval required before activating models, rollback to parent version, and traceable `audit_logs`.
4. **Scientific Dashboard (`frontend/src/`)**
   - React + TypeScript + Vite + Tailwind CSS dark forest-green UI with 21 routes covering Command Centre, Observations, Sensor Nodes & Hex Network, Ecological Map (with coordinate masking), Species Intelligence, Signal DNA, Unknown Discoveries & Clusters, Laboratories, Dataset Studio, Training & Evaluation, Incremental Learning, Adaption AI, Welfare Alerts, Hazards, Approval-Only Drone Requests, API Integrations, Reports & Audit Log, and Settings.
