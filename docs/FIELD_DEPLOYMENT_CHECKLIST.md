# Field Deployment Checklist

Before deploying ForestGuard AI — SignalDNA outside a lab or hackathon demo:

1. **Ecological & Regulatory Approvals**
   - Obtain written forest department research/camera-trap permits and wildlife-disturbance clearance.
   - Verify local aviation (e.g., DGCA) permissions and geofences before enabling any real drone operator workflow.
2. **Site Survey & Node Spacing**
   - Conduct an on-site survey for canopy density, terrain slope, solar insolation, RF/LoRa/cellular coverage, and sensitive habitat corridors.
   - Adjust camera-node (~100 m planning assumption) and service-node (~300 m planning assumption) spacing based on survey data.
3. **Hardware Weatherproofing & Power**
   - Use IP66+ enclosures, desiccant packs, wildlife-safe mounting straps, solar charge controllers with over-discharge cutoff, and LiFePO4 batteries rated for local temperatures.
   - Test low-battery cutoff (<20%), hourly wake rate-limits, and offline SD buffering over a 72-hour soak test.
4. **Security & Data Governance**
   - Enable authentication and role-based access control (RBAC) before exposing the backend beyond localhost.
   - Enable `MASK_SENSITIVE_COORDS=true` for any public or non-officer views of endangered species locations.
   - Switch `DATABASE_URL` to managed PostgreSQL with automated encrypted backups and TLS.
5. **Model Validation**
   - Collect locally verified labelled recordings/photos with clear licences.
   - Evaluate held-out site-split precision/recall/F1 and open-set calibration before human approval and activation.
