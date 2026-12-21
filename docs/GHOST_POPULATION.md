# Mission 02 — The Ghost Population

## Problem Statement
In long-term forest biodiversity monitoring, raw species detection rates can fall or rise dramatically even when actual ecological occupancy has not changed — due to inactive cameras, audio detector outages, shorter active survey minutes, firmware changes, rain, ambient noise, or vegetation obstruction.

**Core directive:** *Discover what is truly disappearing, not merely what is no longer being detected.*

## Pipeline Overview (100% Offline-Capable)
1. **Ingestion & Data Cleaning (`backend/app/ml/ghost/ingest.py`):** Accepts the supplementary ZIP or all 6 CSV files (`sites.csv`, `species.csv`, `surveys.csv`, `detector_outputs.csv`, `habitat_by_wave.csv`, `reference_occupancy.csv`), preserves raw originals untouched under `backend/uploads/ghost_raw/`, normalises identifiers (`site-019` → `SITE-019`, ` W2 ` → `W2`, ` camera ` → `camera`), flags duplicates/missing/invalid values, and produces a full Data-Quality Report.
2. **Strict CAL/BLIND Isolation:** Determines CAL sites from `reference_occupancy.csv` coverage (or explicit manifest column / manual override). Only CAL reference labels are stored in `ghost_reference_occupancy`. Entering any BLIND site into training triggers a hard `ValueError` leakage guard.
3. **Hierarchical Occupancy-Detection Model (`backend/app/ml/ghost/occupancy.py`):** Estimates ecological occupancy `ψ(i,s,w)` and conditional detection `p(i,s,j)`, updating occupancy via Bayesian likelihood across repeated surveys while enforcing zero evidence of absence when `active_minutes == 0`.
4. **Ghost Population Intelligence Engine (`backend/app/ml/ghost/analysis.py`):** Classifies species, site, and regional (`CENTRAL`, `NORTH`, `SOUTH`) trends across waves (`W0`–`W3`) into 7 interpretable categories distinguishing genuine decline/increase from coverage drops, improved detection, sensor reliability issues, or insufficient evidence.
5. **Constrained MILP Field-Verification Planner (`backend/app/ml/ghost/optimizer.py`):** Deterministically selects high-priority field verification sites subject to `Σ(audit_cost_i * x_i) ≤ 30` and `≥ 2` sites per region.
