# Build Log

## Phase 1 — Core SignalDNA Platform
- Scaffolded `forestguard-ai/backend` (FastAPI, SQLAlchemy, librosa, OpenCV, scikit-learn, UMAP, ReportLab, PyTorch CPU, official `adaption==0.21.0` SDK) and `forestguard-ai/frontend` (React 19, TypeScript, Vite, Tailwind CSS v4, Recharts, Leaflet/OpenStreetMap, Lucide).
- Implemented audio/visual feature extraction, rule-based environmental noise and overlap analysis, open-set prototype calibration (Youden's J), late multimodal fusion, cosine DBSCAN clustering, 15-section Discovery Dossiers, PDF/JSON exports, supervised group-split training, and incremental learning.
- Verified Adaption SDK method signatures (`datasets.*`, `autoscientist.*`) directly against installed `adaption==0.21.0` and built all 12 `/api/adaption/*` endpoints.
- Resolved Windows TLS local-issuer error for public APIs by installing `truststore` and injecting it in `app/main.py`; verified live HTTP 200 responses from iNaturalist, GBIF, and Open-Meteo.
- Verified 5/5 baseline pytest cases and clean `tsc -b && vite build`.

## Phase 2 — Distributed Sensor Network, Governance, Safety & Documentation
- Added SQLAlchemy models and idempotent SQLite column upgrades for `sensor_nodes`, `node_neighbours`, `sensor_events`, `welfare_alerts`, `hazard_events`, `drone_requests`, `audit_logs`, and model approval metadata (`is_active`, `approved_by`, `approved_at`, `artifact_sha256`).
- Implemented `/api/nodes` (configurable hex grid, event-triggered capture policy with battery/rate-limit/shutdown guards, neighbour corroboration, offline queue retry, and explicit sensor limitations).
- Implemented `/api/welfare-alerts`, `/api/hazards`, `/api/drone-requests` (strict human-approval state machine), `/api/audit-logs`, `/api/models/{id}/approve`, `/api/models/{id}/rollback`, sensitive coordinate masking (`?mask_coords=true`), and Adaption cost-confirmation guards.
- Added prototype ESP32-CAM firmware (`firmware/esp32_cam_node/esp32_cam_node.ino`).
- Built frontend pages for Sensor Nodes & Hex Network, Welfare Review Alerts, Environmental Hazards, Drone Requests, Audit Log integration, coordinate masking toggle, and model approval/rollback controls.
- Added `backend/tests/test_operations.py` and full `docs/` suite.
