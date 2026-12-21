"""Hierarchical Occupancy-Detection Model for Mission 02: The Ghost Population.

Formulation:
  Occupancy prior:  psi(i, s, w) = P(z_{i,s,w} = 1 | site_i, habitat_{i,w}, species_s, wave_w)
  Detection model:  p(i, s, j)   = P(y_{i,s,j} = 1 | z_{i,s,w} = 1, survey_j, species_s)
  False-positive:   fp(i, s, j)  = P(y_{i,s,j} = 1 | z_{i,s,w} = 0, survey_j)  (calibrated on CAL z=0)
  Posterior:        P(z=1 | y_{1..J}) = psi * L_1 / (psi * L_1 + (1 - psi) * L_0)

Strict CAL/BLIND isolation:
  - Only sites with split == "CAL" and ground-truth labels in GhostReferenceOccupancy are used for
    model fitting, cross-validation, and false-positive calibration.
  - Entering any BLIND site into training raises ValueError.
"""
import math
from collections import defaultdict
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score, precision_score, recall_score
from sqlalchemy.orm import Session
from app.models.tables import (
    GhostRun, GhostSite, GhostSpecies, GhostHabitat, GhostSurvey,
    GhostDetectorOutput, GhostReferenceOccupancy, GhostPrediction, AuditLog
)

MODEL_VERSION = "hierarchical-occ-det-v1"


def _clip_prob(p: float, eps: float = 1e-4) -> float:
    return float(min(max(p, eps), 1.0 - eps))


def _one_hot(val, vocab: list[str]) -> list[float]:
    return [1.0 if val == v else 0.0 for v in vocab]


def _occ_features(site: GhostSite, sp: GhostSpecies, hab: GhostHabitat | None, wave: str, regions: list[str], guilds: list[str], waves: list[str]) -> np.ndarray:
    return np.array([
        (site.elevation_m or 0.0) / 1000.0,
        site.initial_canopy if site.initial_canopy is not None else 0.5,
        site.initial_isolation if site.initial_isolation is not None else 0.5,
        hab.canopy_fraction if (hab and hab.canopy_fraction is not None) else (site.initial_canopy if site.initial_canopy is not None else 0.5),
        hab.fragmentation if (hab and hab.fragmentation is not None) else 0.5,
        hab.disturbance_index if (hab and hab.disturbance_index is not None) else 0.5,
        hab.water_availability if (hab and hab.water_availability is not None) else 0.5,
        sp.conservation_weight or 1.0,
        *_one_hot(site.region, regions),
        *_one_hot(sp.guild, guilds),
        *_one_hot(wave, waves),
    ], dtype=float)


def _det_features(sv: GhostSurvey, sp: GhostSpecies, firmwares: list[str], tods: list[str]) -> np.ndarray:
    sched = sv.scheduled_minutes if sv.scheduled_minutes is not None else 60.0
    act = sv.active_minutes if sv.active_minutes is not None else 0.0
    ratio = min(act / max(sched, 1.0), 1.0) if sched > 0 else 0.0
    is_audio = 1.0 if sv.modality == "audio" else 0.0
    is_cam = 1.0 if sv.modality == "camera" else 0.0
    aud_s = sp.audio_suitability if sp.audio_suitability is not None else 0.5
    cam_s = sp.camera_suitability if sp.camera_suitability is not None else 0.5
    mod_suit = aud_s if is_audio else (cam_s if is_cam else 0.5)
    return np.array([
        math.log1p(max(act, 0.0)) / 5.0,
        ratio,
        is_audio,
        is_cam,
        aud_s,
        cam_s,
        mod_suit,
        sv.noise_index if sv.noise_index is not None else 0.3,
        sv.obstruction_index if sv.obstruction_index is not None else 0.2,
        sv.rain_index if sv.rain_index is not None else 0.2,
        *_one_hot(sv.firmware, firmwares),
        *_one_hot(sv.time_of_day, tods),
    ], dtype=float)


def _fit_pair(X_occ, y_occ, X_det_pos, y_det_pos, fp_rate_default=0.02):
    """Fit occupancy logistic submodel and conditional detection logistic submodel."""
    if len(set(y_occ)) < 2:
        occ_model = ("const", float(np.mean(y_occ)) if len(y_occ) else 0.5)
    else:
        m = LogisticRegression(max_iter=500, C=1.0)
        m.fit(X_occ, y_occ)
        occ_model = ("lr", m)

    if len(y_det_pos) == 0 or len(set(y_det_pos)) < 2:
        det_model = ("const", float(np.mean(y_det_pos)) if len(y_det_pos) else 0.35)
    else:
        dm = LogisticRegression(max_iter=500, C=1.0)
        dm.fit(X_det_pos, y_det_pos)
        det_model = ("lr", dm)
    return occ_model, det_model, fp_rate_default


def _predict_sub(model_tuple, X: np.ndarray) -> np.ndarray:
    kind, m = model_tuple
    if kind == "const":
        return np.full(len(X), _clip_prob(m), dtype=float)
    return np.clip(m.predict_proba(X)[:, 1], 1e-4, 1.0 - 1e-4)


def _posterior_for_unit(psi: float, survey_rows: list[tuple[GhostSurvey, GhostDetectorOutput | None, float]], fp_rate: float):
    """Exact Bayesian occupancy posterior across repeated surveys for one (site, species, wave)."""
    log_l1 = 0.0
    log_l0 = 0.0
    valid_p = []
    raw_dets = []
    total_sched = 0.0
    total_act = 0.0
    missing_det_outputs = 0
    high_interference = 0

    for sv, det, p_det in survey_rows:
        sched = sv.scheduled_minutes or 0.0
        act = sv.active_minutes or 0.0
        total_sched += sched
        total_act += act
        if (sv.noise_index or 0.0) >= 0.7 or (sv.obstruction_index or 0.0) >= 0.7 or (sv.rain_index or 0.0) >= 0.7:
            high_interference += 1
        if det is None or not det.is_valid or det.reported_detection is None:
            missing_det_outputs += 1
            continue
        # Hard scientific guardrail: zero active minutes provides ZERO evidence of absence or presence
        if act <= 0.0:
            continue
        p = _clip_prob(p_det)
        fp = _clip_prob(fp_rate, 1e-3)
        y = int(det.reported_detection)
        raw_dets.append(y)
        valid_p.append(p)
        if y == 1:
            log_l1 += math.log(p)
            log_l0 += math.log(fp)
        else:
            log_l1 += math.log(1.0 - p)
            log_l0 += math.log(1.0 - fp)

    # Combine prior psi with likelihoods in log space for numerical stability
    a = math.log(_clip_prob(psi)) + log_l1
    b = math.log(1.0 - _clip_prob(psi)) + log_l0
    m = max(a, b)
    post = math.exp(a - m) / (math.exp(a - m) + math.exp(b - m))

    # Cumulative detection probability if occupied: 1 - prod(1 - p_j)
    cum_det = 1.0 - math.prod(1.0 - p for p in valid_p) if valid_p else 0.0
    coverage = (total_act / total_sched) if total_sched > 0 else 0.0
    raw_rate = float(np.mean(raw_dets)) if raw_dets else None
    mean_p = float(np.mean(valid_p)) if valid_p else 0.0

    warnings = []
    if len(survey_rows) < 2:
        warnings.append("Too few repeat surveys (<2).")
    if coverage < 0.35 or total_act <= 0:
        warnings.append("Poor active survey coverage (zero or low active minutes).")
    if missing_det_outputs > 0:
        warnings.append(f"{missing_det_outputs} survey(s) missing or invalid detector outputs.")
    if survey_rows and high_interference / len(survey_rows) >= 0.5:
        warnings.append("High environmental interference (noise, rain, or obstruction).")

    return {
        "posterior": float(post),
        "mean_p": mean_p,
        "effective_effort": float(cum_det),
        "coverage": float(min(max(coverage, 0.0), 1.0)),
        "raw_rate": raw_rate,
        "n_valid_surveys": len(valid_p),
        "n_surveys": len(survey_rows),
        "warnings": warnings,
    }


def _confidence_category(uncertainty: float, effort: float, n_valid: int) -> str:
    if n_valid == 0 or effort < 0.15:
        return "Insufficient evidence"
    if uncertainty <= 0.14 and effort >= 0.65:
        return "High confidence"
    if uncertainty <= 0.28 and effort >= 0.35:
        return "Moderate confidence"
    return "Low confidence"


def _calibration_bins(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 5) -> list[dict]:
    bins = []
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (y_prob >= lo) & (y_prob <= hi if i == n_bins - 1 else y_prob < hi)
        if mask.sum() == 0:
            continue
        bins.append({
            "bin": f"{lo:.1f}-{hi:.1f}",
            "n": int(mask.sum()),
            "mean_pred": round(float(y_prob[mask].mean()), 4),
            "observed_rate": round(float(y_true[mask].mean()), 4),
        })
    return bins


def train_and_predict(db: Session, run_id: int | None = None) -> dict:
    """Train hierarchical occupancy-detection model strictly on CAL sites, run site-grouped CV, and predict on CAL + BLIND."""
    run = db.get(GhostRun, run_id) if run_id else db.query(GhostRun).order_by(GhostRun.id.desc()).first()
    if not run:
        raise ValueError("No Ghost Population dataset ingested yet. Ingest the 6 CSV files first.")

    sites = {s.site_id: s for s in db.query(GhostSite).all()}
    species = {sp.species_id: sp for sp in db.query(GhostSpecies).all()}
    habs = {(h.site_id, h.wave): h for h in db.query(GhostHabitat).all()}
    surveys = db.query(GhostSurvey).all()
    det_map = {(d.survey_id, d.species_id): d for d in db.query(GhostDetectorOutput).all()}
    refs = db.query(GhostReferenceOccupancy).all()

    if not refs:
        raise ValueError("No CAL reference occupancy labels found; cannot train occupancy model.")

    # HARD CAL/BLIND ISOLATION ASSERTION
    for r in refs:
        st = sites.get(r.site_id)
        if not st or st.split != "CAL":
            raise ValueError(f"BLIND site leakage detected: site {r.site_id} is not in CAL split.")

    regions = sorted({s.region for s in sites.values()})
    guilds = sorted({sp.guild for sp in species.values()})
    waves = sorted({sv.wave for sv in surveys} | {r.wave for r in refs})
    firmwares = sorted({sv.firmware for sv in surveys if sv.firmware})
    tods = sorted({sv.time_of_day for sv in surveys if sv.time_of_day})

    # Group surveys by (site_id, wave)
    surv_by_sw = defaultdict(list)
    for sv in surveys:
        surv_by_sw[(sv.site_id, sv.wave)].append(sv)

    # Build CAL training arrays
    cal_units = []
    X_occ_cal, y_occ_cal, groups_cal = [], [], []
    X_det_pos_cal, y_det_pos_cal, groups_det_cal = [], [], []
    fp_num = fp_den = 0

    for r in refs:
        st, sp = sites[r.site_id], species[r.species_id]
        hab = habs.get((r.site_id, r.wave))
        x_o = _occ_features(st, sp, hab, r.wave, regions, guilds, waves)
        X_occ_cal.append(x_o)
        y_occ_cal.append(int(r.occupied))
        groups_cal.append(r.site_id)
        cal_units.append((r.site_id, r.species_id, r.wave, int(r.occupied), x_o))

        for sv in surv_by_sw.get((r.site_id, r.wave), []):
            det = det_map.get((sv.survey_id, r.species_id))
            if not det or not det.is_valid or det.reported_detection is None or (sv.active_minutes or 0.0) <= 0:
                continue
            if r.occupied == 1:
                X_det_pos_cal.append(_det_features(sv, sp, firmwares, tods))
                y_det_pos_cal.append(int(det.reported_detection))
                groups_det_cal.append(r.site_id)
            else:
                fp_den += 1
                fp_num += int(det.reported_detection)

    X_occ_cal = np.array(X_occ_cal, dtype=float)
    y_occ_cal = np.array(y_occ_cal, dtype=int)
    groups_cal = np.array(groups_cal)
    X_det_pos_cal = np.array(X_det_pos_cal, dtype=float) if X_det_pos_cal else np.zeros((0, 10 + len(firmwares) + len(tods)))
    y_det_pos_cal = np.array(y_det_pos_cal, dtype=int) if y_det_pos_cal else np.zeros(0, dtype=int)
    groups_det_cal = np.array(groups_det_cal) if groups_det_cal else np.array([])
    fp_rate = _clip_prob((fp_num + 0.5) / (fp_den + 25.0), 1e-3)  # Laplace-smoothed empirical FP rate

    # Site-grouped K-fold CV strictly on CAL
    uniq_cal_sites = sorted(set(groups_cal.tolist()))
    n_splits = min(5, len(uniq_cal_sites))
    oof_occ = np.zeros(len(cal_units), dtype=float)
    oof_raw = np.zeros(len(cal_units), dtype=float)
    oof_det_true, oof_det_pred = [], []
    fold_models = []

    if n_splits >= 2:
        gkf = GroupKFold(n_splits=n_splits)
        for tr_idx, va_idx in gkf.split(X_occ_cal, y_occ_cal, groups_cal):
            tr_sites = set(groups_cal[tr_idx].tolist())
            va_sites = set(groups_cal[va_idx].tolist())
            assert not (tr_sites & va_sites), "Site leakage across CV folds!"

            det_tr = np.isin(groups_det_cal, list(tr_sites)) if len(groups_det_cal) else np.array([], dtype=bool)
            det_va = np.isin(groups_det_cal, list(va_sites)) if len(groups_det_cal) else np.array([], dtype=bool)
            occ_m, det_m, _ = _fit_pair(
                X_occ_cal[tr_idx], y_occ_cal[tr_idx],
                X_det_pos_cal[det_tr] if det_tr.any() else np.zeros((0, X_det_pos_cal.shape[1])),
                y_det_pos_cal[det_tr] if det_tr.any() else np.zeros(0, dtype=int),
                fp_rate,
            )
            fold_models.append((occ_m, det_m))
            if det_va.any():
                oof_det_true.extend(y_det_pos_cal[det_va].tolist())
                oof_det_pred.extend(_predict_sub(det_m, X_det_pos_cal[det_va]).tolist())

            psi_va = _predict_sub(occ_m, X_occ_cal[va_idx])
            for k, idx in enumerate(va_idx):
                sid, spid, w, _, _ = cal_units[idx]
                sp = species[spid]
                sv_list = surv_by_sw.get((sid, w), [])
                if sv_list:
                    Xd = np.array([_det_features(sv, sp, firmwares, tods) for sv in sv_list], dtype=float)
                    ps = _predict_sub(det_m, Xd)
                else:
                    ps = []
                rows = [(sv, det_map.get((sv.survey_id, spid)), float(ps[j])) for j, sv in enumerate(sv_list)]
                res = _posterior_for_unit(float(psi_va[k]), rows, fp_rate)
                oof_occ[idx] = res["posterior"]
                oof_raw[idx] = res["raw_rate"] if res["raw_rate"] is not None else 0.0
    else:
        occ_m, det_m, _ = _fit_pair(X_occ_cal, y_occ_cal, X_det_pos_cal, y_det_pos_cal, fp_rate)
        fold_models.append((occ_m, det_m))
        oof_occ[:] = _predict_sub(occ_m, X_occ_cal)

    # Compute CAL validation metrics vs Raw Detection Baseline
    def _eval_probs(y_t, y_p):
        yp = np.clip(y_p, 1e-6, 1 - 1e-6)
        pred_bin = (yp >= 0.5).astype(int)
        return {
            "brier_score": round(float(brier_score_loss(y_t, yp)), 4),
            "log_loss": round(float(log_loss(y_t, yp, labels=[0, 1])), 4),
            "roc_auc": round(float(roc_auc_score(y_t, yp)), 4) if len(set(y_t.tolist())) > 1 else None,
            "precision": round(float(precision_score(y_t, pred_bin, zero_division=0)), 4),
            "recall": round(float(recall_score(y_t, pred_bin, zero_division=0)), 4),
            "calibration": _calibration_bins(y_t, yp),
        }

    occ_metrics = _eval_probs(y_occ_cal, oof_occ)
    raw_metrics = _eval_probs(y_occ_cal, oof_raw)
    det_metrics = _eval_probs(np.array(oof_det_true), np.array(oof_det_pred)) if oof_det_true else None

    metrics_summary = {
        "validation_strategy": f"Site-grouped {n_splits}-fold cross-validation strictly on CAL sites ({len(uniq_cal_sites)} sites, {len(cal_units)} site-species-wave units; 0 BLIND sites used).",
        "occupancy_model": occ_metrics,
        "raw_detection_baseline": raw_metrics,
        "improvement_vs_raw": {
            "brier_delta": round(raw_metrics["brier_score"] - occ_metrics["brier_score"], 4),
            "log_loss_delta": round(raw_metrics["log_loss"] - occ_metrics["log_loss"], 4),
            "roc_auc_delta": round((occ_metrics["roc_auc"] - raw_metrics["roc_auc"]), 4) if (occ_metrics["roc_auc"] is not None and raw_metrics["roc_auc"] is not None) else None,
        },
        "detection_submodel": det_metrics,
        "calibrated_false_positive_rate": round(fp_rate, 4),
    }

    # Fit final full-CAL model for independent inference
    full_occ_m, full_det_m, _ = _fit_pair(X_occ_cal, y_occ_cal, X_det_pos_cal, y_det_pos_cal, fp_rate)

    # Generate predictions for ALL (site, species, wave) across CAL and BLIND
    db.query(GhostPrediction).filter_by(run_id=run.id).delete()
    pred_objs = []
    for sid, st in sites.items():
        for spid, sp in species.items():
            for w in waves:
                hab = habs.get((sid, w))
                xo = _occ_features(st, sp, hab, w, regions, guilds, waves).reshape(1, -1)
                psi_full = float(_predict_sub(full_occ_m, xo)[0])
                sv_list = surv_by_sw.get((sid, w), [])
                Xd = np.array([_det_features(sv, sp, firmwares, tods) for sv in sv_list], dtype=float) if sv_list else None
                ps_full = _predict_sub(full_det_m, Xd) if Xd is not None else []
                rows_full = [(sv, det_map.get((sv.survey_id, spid)), float(ps_full[j])) for j, sv in enumerate(sv_list)]
                res = _posterior_for_unit(psi_full, rows_full, fp_rate)

                # Parameter uncertainty across CV fold ensemble + posterior binomial uncertainty
                fold_posts = []
                for fm_occ, fm_det in fold_models:
                    psi_f = float(_predict_sub(fm_occ, xo)[0])
                    ps_f = _predict_sub(fm_det, Xd) if Xd is not None else []
                    r_f = [(sv, det_map.get((sv.survey_id, spid)), float(ps_f[j])) for j, sv in enumerate(sv_list)]
                    fold_posts.append(_posterior_for_unit(psi_f, r_f, fp_rate)["posterior"])
                epistemic_sd = float(np.std(fold_posts)) if len(fold_posts) > 1 else 0.08
                aleatoric_sd = math.sqrt(res["posterior"] * (1.0 - res["posterior"])) * (1.0 - 0.5 * res["effective_effort"])
                unc = float(min(math.sqrt(epistemic_sd ** 2 + (0.5 * aleatoric_sd) ** 2), 0.5))
                ci_lo = float(max(0.0, res["posterior"] - 1.645 * unc))
                ci_hi = float(min(1.0, res["posterior"] + 1.645 * unc))
                conf_cat = _confidence_category(unc, res["effective_effort"], res["n_valid_surveys"])

                pred_objs.append(GhostPrediction(
                    run_id=run.id, site_id=sid, species_id=spid, wave=w, split=st.split,
                    raw_detection_rate=res["raw_rate"],
                    estimated_occupancy=round(res["posterior"], 4),
                    detection_prob=round(res["mean_p"], 4),
                    ci_low=round(ci_lo, 4), ci_high=round(ci_hi, 4),
                    uncertainty=round(unc, 4),
                    confidence_category=conf_cat,
                    effective_effort=round(res["effective_effort"], 4),
                    observation_coverage=round(res["coverage"], 4),
                    n_surveys=res["n_surveys"],
                    warnings=res["warnings"],
                ))

    db.bulk_save_objects(pred_objs)
    run.status = "trained"
    run.model_version = MODEL_VERSION
    run.model_metrics = metrics_summary
    run.parameters = {"fp_rate": fp_rate, "cv_folds": n_splits, "cal_sites": len(uniq_cal_sites)}
    db.add(AuditLog(actor="system", action="ghost_model_trained", target_type="ghost_run", target_id=str(run.id),
                    details={"cal_sites": len(uniq_cal_sites), "predictions": len(pred_objs), "brier": occ_metrics["brier_score"]}))
    db.commit()

    # Run Ghost trend classification immediately so predictions have trend_category & priority_score
    from app.ml.ghost.analysis import classify_all_trends
    classify_all_trends(db, run.id)
    return {"run_id": run.id, "model_version": MODEL_VERSION, "predictions_generated": len(pred_objs), "metrics": metrics_summary}
