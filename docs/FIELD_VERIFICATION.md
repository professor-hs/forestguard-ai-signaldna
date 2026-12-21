# Field-Verification Site Optimisation

## Mathematical Formulation
Implemented in `backend/app/ml/ghost/optimizer.py` using `scipy.optimize.milp` (deterministic Mixed-Integer Linear Programming):

- **Decision variable:** $x_i \in \{0, 1\}$ for each monitoring site $i$.
- **Budget constraint:** $\sum_i \text{audit\_cost}_i \cdot x_i \le 30$ (configurable via UI/API).
- **Regional coverage constraint:** $\sum_{i \in r} x_i \ge 2$ for every region $r \in \{\text{CENTRAL}, \text{NORTH}, \text{SOUTH}\}$ (configurable).
- **Objective:** Maximise $\sum_i \text{priority}_i \cdot x_i$.

## Configurable Priority Score
Each site's priority score combines:
- Occupancy uncertainty (`0.25`)
- Suspected genuine ecological decline weighted by conservation weight (`0.25`)
- Mean species conservation weight (`0.15`)
- Observation bias gap `|raw_detection - estimated_occupancy|` (`0.15`)
- Habitat change across waves (`0.10`)
- Sensor reliability / coverage deficit (`0.10`)

## Safeguards
- If no feasible solution exists (e.g., budget too small to select 2 sites per region), the API returns `feasible: false` with an explicit explanation — it never silently violates the budget or regional minimum.
- Scientific users can pass `manual_include` / `manual_exclude` overrides; manually forced sites are flagged `manual_override: true` and recorded in `audit_logs`.
