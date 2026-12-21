"""Constrained Integer Linear Programming (MILP) optimizer for Mission 02 Field-Verification Site Selection.

Decision variable: x_i in {0, 1} for each monitoring site i.
Constraints:
  1. Sum(audit_cost_i * x_i) <= budget_limit (default 30 resource units)
  2. Sum_{i in region r}(x_i) >= min_per_region (default 2 sites per region)
Objective:
  Maximise Sum(priority_i * x_i) deterministically via scipy.optimize.milp.
"""
from collections import defaultdict
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds
from sqlalchemy.orm import Session
from app.models.tables import GhostSite, GhostSpecies, GhostHabitat, GhostPrediction, GhostVerificationPlan, AuditLog

DEFAULT_WEIGHTS = {
    "uncertainty": 0.25,
    "suspected_decline": 0.25,
    "conservation_weight": 0.15,
    "observation_bias": 0.15,
    "habitat_change": 0.10,
    "sensor_reliability": 0.10,
}


def compute_site_priorities(db: Session, run_id: int, weights: dict | None = None) -> list[dict]:
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    sites = db.query(GhostSite).order_by(GhostSite.site_id).all()
    species = {s.species_id: s for s in db.query(GhostSpecies).all()}
    preds = db.query(GhostPrediction).filter_by(run_id=run_id).all()
    habs = defaultdict(list)
    for h in db.query(GhostHabitat).all():
        habs[h.site_id].append(h)

    by_site = defaultdict(list)
    for p in preds:
        by_site[p.site_id].append(p)

    rows = []
    for st in sites:
        ps = by_site.get(st.site_id, [])
        if ps:
            # group by species for decline calculation
            sp_map = defaultdict(list)
            for p in ps:
                sp_map[p.species_id].append(p)
            declines = []
            cws = []
            for spid, plist in sp_map.items():
                plist.sort(key=lambda x: x.wave)
                d_occ = plist[-1].estimated_occupancy - plist[0].estimated_occupancy
                cw = (species[spid].conservation_weight if spid in species else 1.0) or 1.0
                declines.append(max(0.0, -d_occ) * cw)
                cws.append(cw)
            unc = float(np.mean([p.uncertainty for p in ps]))
            decline = float(np.mean(declines)) if declines else 0.0
            cw_norm = float(np.mean(cws)) / max(max(cws, default=1.0), 1.0)
            bias_gap = float(np.mean([abs((p.raw_detection_rate or 0.0) - p.estimated_occupancy) for p in ps]))
            sensor_rel_issue = float(np.mean([1.0 - p.observation_coverage for p in ps]))
            mean_occ = float(np.mean([p.estimated_occupancy for p in ps]))
            mean_cov = float(np.mean([p.observation_coverage for p in ps]))
        else:
            unc, decline, cw_norm, bias_gap, sensor_rel_issue, mean_occ, mean_cov = 0.5, 0.0, 0.5, 0.0, 1.0, 0.0, 0.0

        hs = sorted(habs.get(st.site_id, []), key=lambda h: h.wave)
        if len(hs) >= 2 and hs[0].canopy_fraction is not None and hs[-1].canopy_fraction is not None:
            hab_change = abs(hs[-1].canopy_fraction - hs[0].canopy_fraction) + abs((hs[-1].disturbance_index or 0.0) - (hs[0].disturbance_index or 0.0))
        else:
            hab_change = 0.0

        score = (
            w["uncertainty"] * unc
            + w["suspected_decline"] * decline
            + w["conservation_weight"] * cw_norm
            + w["observation_bias"] * bias_gap
            + w["habitat_change"] * min(hab_change, 1.0)
            + w["sensor_reliability"] * sensor_rel_issue
        )
        reasons = []
        if unc >= 0.22: reasons.append(f"high occupancy uncertainty ({unc:.2f})")
        if decline >= 0.08: reasons.append(f"suspected decline signal ({decline:.2f})")
        if bias_gap >= 0.12: reasons.append(f"large detection-vs-occupancy bias gap ({bias_gap:.2f})")
        if sensor_rel_issue >= 0.35: reasons.append(f"low active survey coverage ({mean_cov:.0%})")
        if hab_change >= 0.15: reasons.append(f"notable habitat change ({hab_change:.2f})")
        if not reasons: reasons.append("balanced scientific value under budget/regional constraints")

        rows.append({
            "site_id": st.site_id, "region": st.region, "split": st.split,
            "audit_cost": float(st.audit_cost),
            "priority": round(float(score), 4),
            "uncertainty": round(unc, 4),
            "suspected_decline": round(decline, 4),
            "observation_bias": round(bias_gap, 4),
            "observation_coverage": round(mean_cov, 4),
            "estimated_occupancy": round(mean_occ, 4),
            "habitat_change": round(hab_change, 4),
            "reason": "; ".join(reasons),
        })
    return rows


def validate_selection(site_rows: list[dict], selected_ids: set[str], budget_limit: float = 30.0, min_per_region: int = 2) -> dict:
    """Strictly validate budget and regional minimum constraints. Never silently violates either."""
    by_id = {r["site_id"]: r for r in site_rows}
    regions = sorted({r["region"] for r in site_rows})
    chosen = [by_id[s] for s in sorted(selected_ids) if s in by_id]
    total_cost = round(sum(c["audit_cost"] for c in chosen), 4)
    reg_counts = {reg: sum(1 for c in chosen if c["region"] == reg) for reg in regions}
    violations = []
    if total_cost > budget_limit + 1e-6:
        violations.append(f"Total audit cost ({total_cost}) exceeds budget limit ({budget_limit}).")
    for reg, cnt in reg_counts.items():
        if cnt < min_per_region:
            violations.append(f"Region {reg} has only {cnt} selected site(s); minimum required is {min_per_region}.")
    return {
        "valid": len(violations) == 0,
        "violations": violations,
        "total_cost": total_cost,
        "remaining_budget": round(budget_limit - total_cost, 4),
        "regional_counts": reg_counts,
        "total_priority": round(sum(c["priority"] for c in chosen), 4),
    }


def optimize_field_verification(
    db: Session,
    run_id: int,
    budget_limit: float = 30.0,
    min_per_region: int = 2,
    weights: dict | None = None,
    manual_include: list[str] | None = None,
    manual_exclude: list[str] | None = None,
    actor: str = "system",
) -> dict:
    """Solve deterministic MILP for constrained field-verification site selection."""
    site_rows = compute_site_priorities(db, run_id, weights)
    if not site_rows:
        raise ValueError("No sites available for field-verification optimisation.")

    n = len(site_rows)
    regions = sorted({r["region"] for r in site_rows})
    costs = np.array([r["audit_cost"] for r in site_rows], dtype=float)
    prios = np.array([r["priority"] for r in site_rows], dtype=float)

    # Objective: maximize prios => minimize -prios (deterministic tiny tie-breaker by index)
    c_obj = -(prios + np.linspace(1e-7, 0.0, n))
    integrality = np.ones(n, dtype=int)
    lb = np.zeros(n, dtype=float)
    ub = np.ones(n, dtype=float)

    inc_set = set(manual_include or [])
    exc_set = set(manual_exclude or [])
    for i, r in enumerate(site_rows):
        if r["site_id"] in inc_set:
            lb[i] = 1.0
        if r["site_id"] in exc_set:
            ub[i] = 0.0

    A_rows = [costs]
    l_bounds = [-np.inf]
    u_bounds = [float(budget_limit)]

    for reg in regions:
        row = np.array([1.0 if r["region"] == reg else 0.0 for r in site_rows], dtype=float)
        A_rows.append(row)
        l_bounds.append(float(min_per_region))
        u_bounds.append(np.inf)

    res = milp(
        c=c_obj,
        integrality=integrality,
        bounds=Bounds(lb, ub),
        constraints=LinearConstraint(np.vstack(A_rows), l_bounds, u_bounds),
    )

    if not res.success or res.x is None:
        msg = f"No feasible field-verification plan exists under budget={budget_limit} and min_per_region={min_per_region}: {res.message}"
        plan = GhostVerificationPlan(
            run_id=run_id, budget_limit=budget_limit, min_per_region=min_per_region,
            total_cost=0.0, remaining_budget=budget_limit, feasible=False, message=msg,
            selected_sites=[], manual_overrides={"include": sorted(inc_set), "exclude": sorted(exc_set)},
        )
        db.add(plan); db.commit()
        return {"plan_id": plan.id, "feasible": False, "message": msg, "selected_sites": [], "validation": {"valid": False, "violations": [msg]}}

    selected_ids = {site_rows[i]["site_id"] for i in range(n) if res.x[i] >= 0.5}
    validation = validate_selection(site_rows, selected_ids, budget_limit, min_per_region)
    selected = []
    for r in site_rows:
        if r["site_id"] in selected_ids:
            selected.append({**r, "manual_override": r["site_id"] in inc_set})
    selected.sort(key=lambda x: (-x["priority"], x["site_id"]))

    plan = GhostVerificationPlan(
        run_id=run_id, budget_limit=budget_limit, min_per_region=min_per_region,
        total_cost=validation["total_cost"], remaining_budget=validation["remaining_budget"],
        feasible=validation["valid"],
        message="Optimal deterministic MILP solution satisfying budget and regional coverage constraints." if validation["valid"] else "; ".join(validation["violations"]),
        selected_sites=selected,
        manual_overrides={"include": sorted(inc_set), "exclude": sorted(exc_set)},
    )
    db.add(plan); db.flush()
    db.add(AuditLog(actor=actor, action="ghost_field_verification_optimized", target_type="ghost_verification_plan", target_id=str(plan.id),
                    details={"budget_limit": budget_limit, "total_cost": validation["total_cost"], "n_selected": len(selected), "manual_overrides": bool(inc_set or exc_set)}))
    db.commit()
    return {
        "plan_id": plan.id, "run_id": run_id, "feasible": plan.feasible, "message": plan.message,
        "budget_limit": budget_limit, "min_per_region": min_per_region,
        "total_cost": validation["total_cost"], "remaining_budget": validation["remaining_budget"],
        "total_priority": validation["total_priority"], "regional_counts": validation["regional_counts"],
        "validation": validation, "selected_sites": selected, "manual_overrides": plan.manual_overrides,
    }
