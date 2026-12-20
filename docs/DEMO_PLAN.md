# Live Demo Plan (5-Minute Judge Walkthrough)

1. **Command Centre (`/`) — 60s**
   - Show clean dark forest-green scientific interface and real-time backend status.
   - Click **RUN DISCOVERY EXPEDITION** to ingest real licensed iNaturalist observations around the Nilgiris (explicitly tagged `DEMO DATA`), withhold a deterministic subset of species for genuine open-set testing, run feature extraction, novelty scoring, DBSCAN clustering, weather enrichment, and generate an expedition PDF report.
2. **Discovery Clusters & Dossier (`/clusters` -> `/discoveries/:id`) — 60s**
   - Show the interactive 2D embedding scatter plot (`UNKNOWN-001`, etc.) and click a cluster to open its **15-section Discovery Dossier**.
   - Highlight the transparent priority formula (`novelty`, `recurrence`, `reliability`), uncertainty explanation, missing evidence, non-species-confirmation disclaimer, and click **PDF** / **JSON** export.
3. **Sensor Nodes & Hex Network (`/nodes`) — 45s**
   - Create a configurable simulated hex grid (100 m camera / 300 m service planning assumptions).
   - Trigger a simulated PIR event with neighbour corroboration, demonstrate low-battery / manual shutdown override, and show the explicit Sensor Limitations panel.
4. **Safety & Conservation Governance (`/welfare`, `/hazards`, `/drones`, `/reports`) — 45s**
   - Show **Welfare Review Alerts** ("possible welfare concern, not diagnosis"), **Environmental Hazards** (no autonomous suppression), **Drone Requests** (approval-only state machine with operator/permission/geofence/weather checks), and the traceable **Audit Log**.
5. **Adaption AI Workspace (`/adaption`) & API Integrations (`/integrations`) — 60s**
   - Show live connection tests passing for iNaturalist, GBIF, and Open-Meteo.
   - Show the official `adaption==0.21.0` SDK workspace: prepare the biodiversity instruction/response CSV with provenance tags, show the cost-confirmation guard, and demonstrate the 7-stage evidence tracker (honestly showing `CONNECT ADAPTION ACCOUNT` if `ADAPTION_API_KEY` is unset, or live Adaptive Data + AutoScientist runs when configured).
