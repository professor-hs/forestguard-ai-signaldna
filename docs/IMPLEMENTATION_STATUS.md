# Implementation Status

Last verified: 2026-12-21

| Subsystem | Status | Evidence / Notes |
| --- | --- | --- |
| FastAPI Backend & SQLAlchemy DB | **Implemented & Tested** | SQLite WAL (`signaldna.db`), PostgreSQL-compatible schema, 20+ tables. |
| Audio SignalDNA & Noise/Overlap | **Implemented & Tested** | `librosa` 16 kHz mono, MFCC + delta, log-Mel, spectral/pitch/rhythm, clipping/SNR, spectrogram PNG, rule-based noise & overlap regions. |
| Visual SignalDNA & Quality | **Implemented & Tested** | OpenCV/Pillow validation, blur/brightness/obstruction scoring, handcrafted visual embedding + optional ResNet-18 (`IMAGE_BACKBONE=resnet18`). |
| Open-Set Novelty & Late Fusion | **Implemented & Tested** | Per-modality prototypes, Youden's J LOO threshold calibration, modality-aware late fusion (handles missing modalities without negative penalty). |
| Autonomous Clustering & Discovery Dossiers | **Implemented & Tested** | Fused cosine DBSCAN, UMAP/PCA 2D explorer, dynamic `UNKNOWN-###` IDs, configurable priority formula, 15-section JSON & ReportLab PDF export. |
| Dataset Studio & Supervised Training | **Implemented & Tested** | Batch upload, SHA-256 deduplication, metadata validation, group-aware (leakage-safe) splits, MLP/LogReg training, confusion matrix, human model approval & rollback. |
| Incremental Learning | **Implemented & Tested** | Verified-label prototype updates with full replay buffer and before/after LOO accuracy comparison. |
| Sensor Nodes, Hex Network & Capture Policy | **Implemented & Tested** | Configurable hex grid, PIR/ultrasonic/acoustic wake policy, battery floor, hourly rate-limit, manual shutdown override, neighbour corroboration, offline queue retry, ESP32-CAM firmware sketch. |
| Welfare Alerts, Hazards & Approval-Only Drones | **Implemented & Tested** | Possible welfare concerns (no diagnoses), evidence-backed hazard indicators (no autonomous suppression), strict drone approval state machine, traceable audit log. |
| Public Biodiversity APIs | **Implemented & Live-Tested** | iNaturalist (HTTP 200), GBIF (HTTP 200), Open-Meteo (HTTP 200), Xeno-canto (live HTTP 401 without `XENO_CANTO_API_KEY`). |
| Adaption AI SDK Integration | **Implemented & Tested** | Official `adaption==0.21.0` SDK across 12 endpoints, cost-confirmation guard, honest `CONNECT ADAPTION ACCOUNT` without key. |
| Deep Spectrogram CNN / CLAP & Source Separation | **Pending** | Baseline MLP/LogReg over acoustic embeddings and multi-band overlap detection are active; full neural audio training and source separation are documented as pending. |
| Local Hardware Field Deployment | **Requires Hardware & Site Survey** | Prototype firmware provided in `firmware/esp32_cam_node/esp32_cam_node.ino`; dashboard includes clearly labelled `DEMO DATA` / simulated workflows. |
