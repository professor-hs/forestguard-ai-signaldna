"""Ghost Population Intelligence Engine: temporal trends, regional comparison, and observation-bias diagnostics."""
from collections import defaultdict
import numpy as np
from sqlalchemy.orm import Session
from app.models.tables import GhostSite, GhostSpecies, GhostSurvey, GhostDetectorOutput, GhostHabitat, GhostPrediction

TREND_CATEGORIES = [
    "Likely genuine ecological decline",
    "Likely genuine ecological increase",
    "Stable estimated occupancy",
    "Apparent decline caused by reduced observation coverage",
    "Apparent increase caused by improved detection",
    "Sensor or detector reliability issue",
    "Insufficient evidence",
]


def classify_trend(delta_occ: float, delta_raw: float | None, delta_cov: float, delta_det: float, mean_unc: float, mean_effort: float, n_waves: int) -> tuple[str, str]:
    """Classify a species/site/region trajectory into one of the 7 Ghost Population categories with an explanation."""
    if n_waves < 2 or mean_effort < 0.18 or mean_unc > 0.34:
        return (
            "Insufficient evidence",
            f"Mean effective detection effort ({mean_effort:.2f}) or uncertainty ({mean_unc:.2f}) is too weak to distinguish ecological change from survey noise.",
        )
    # Sensor/detector reliability drop: detection probability dropped sharply while occupancy stayed relatively stable
    if delta_det <= -0.15 and abs(delta_occ) < 0.12:
        return (
            "Sensor or detector reliability issue",
            f"Estimated detection probability dropped by {delta_det:+.2f} across waves while estimated occupancy changed only {delta_occ:+.2f}.",
        )
    # Apparent decline caused by reduced coverage
    if delta_raw is not None and delta_raw <= -0.10 and abs(delta_occ) < 0.10 and (delta_cov <= -0.10 or delta_det <= -0.08):
        return (
            "Apparent decline caused by reduced observation coverage",
            f"Raw detection rate fell {delta_raw:+.2f}, but active coverage changed {delta_cov:+.2f} and bias-corrected occupancy remained near stable ({delta_occ:+.2f}).",
        )
    # Apparent increase caused by improved detection
    if delta_raw is not None and delta_raw >= 0.10 and abs(delta_occ) < 0.10 and (delta_cov >= 0.10 or delta_det >= 0.08):
        return (
            "Apparent increase caused by improved detection",
            f"Raw detection rate rose {delta_raw:+.2f} alongside higher detection/coverage ({delta_det:+.2f} / {delta_cov:+.2f}), while corrected occupancy shifted only {delta_occ:+.2f}.",
        )
    if delta_occ <= -0.12 and mean_effort >= 0.30:
        return (
            "Likely genuine ecological decline",
            f"Bias-corrected occupancy declined {delta_occ:+.2f} across repeated waves with adequate effective effort ({mean_effort:.2f}, uncertainty {mean_unc:.2f}).",
        )
    if delta_occ >= 0.12 and mean_effort >= 0.30:
        return (
            "Likely genuine ecological increase",
            f"Bias-corrected occupancy increased {delta_occ:+.2f} across waves after accounting for survey effort and detection reliability.",
        )
    return (
        "Stable estimated occupancy",
        f"Bias-corrected occupancy remained stable ({delta_occ:+.2f}) across waves (effective effort {mean_effort:.2f}).",
    )


def classify_all_trends(db: Session, run_id: int):
    """Populate trend_category, explanation, and priority_score on GhostPrediction rows."""
    preds = db.query(GhostPrediction).filter_by(run_id=run_id).all()
    species = {s.species_id: s for s in db.query(GhostSpecies).all()}
    by_ss = defaultdict(list)
    for p in preds:
        by_ss[(p.site_id, p.species_id)].append(p)

    for (sid, spid), plist in by_ss.items():
        plist.sort(key=lambda x: x.wave)
        first, last = plist[0], plist[-1]
        d_occ = last.estimated_occupancy - first.estimated_occupancy
        d_raw = (last.raw_detection_rate - first.raw_detection_rate) if (last.raw_detection_rate is not None and first.raw_detection_rate is not None) else None
        d_cov = last.observation_coverage - first.observation_coverage
        d_det = (last.detection_prob or 0.0) - (first.detection_prob or 0.0)
        m_unc = float(np.mean([x.uncertainty for x in plist]))
        m_eff = float(np.mean([x.effective_effort for x in plist]))
        cat, expl = classify_trend(d_occ, d_raw, d_cov, d_det, m_unc, m_eff, len(plist))
        cw = (species[spid].conservation_weight if spid in species else 1.0) or 1.0
        decline_signal = max(0.0, -d_occ)
        bias_gap = abs((last.raw_detection_rate or 0.0) - last.estimated_occupancy)
        prio = cw * (0.35 * last.uncertainty + 0.35 * decline_signal + 0.30 * bias_gap)
        for x in plist:
            x.trend_category = cat
            x.explanation = expl
            x.priority_score = round(float(prio), 4)
    db.commit()


def species_trends(db: Session, run_id: int) -> list[dict]:
    preds = db.query(GhostPrediction).filter_by(run_id=run_id).all()
    species = {s.species_id: s for s in db.query(GhostSpecies).all()}
    by_sp = defaultdict(lambda: defaultdict(list))
    for p in preds:
        by_sp[p.species_id][p.wave].append(p)

    out = []
    for spid, sp in sorted(species.items()):
        wmap = by_sp.get(spid, {})
        waves = sorted(wmap.keys())
        timeline = []
        for w in waves:
            ps = wmap[w]
            raws = [x.raw_detection_rate for x in ps if x.raw_detection_rate is not None]
            timeline.append({
                "wave": w,
                "estimated_occupancy": round(float(np.mean([x.estimated_occupancy for x in ps])), 4),
                "raw_detection_rate": round(float(np.mean(raws)), 4) if raws else None,
                "detection_prob": round(float(np.mean([x.detection_prob or 0.0 for x in ps])), 4),
                "uncertainty": round(float(np.mean([x.uncertainty for x in ps])), 4),
                "observation_coverage": round(float(np.mean([x.observation_coverage for x in ps])), 4),
                "effective_effort": round(float(np.mean([x.effective_effort for x in ps])), 4),
            })
        if len(timeline) >= 2:
            f, l = timeline[0], timeline[-1]
            d_occ = l["estimated_occupancy"] - f["estimated_occupancy"]
            d_raw = (l["raw_detection_rate"] - f["raw_detection_rate"]) if (l["raw_detection_rate"] is not None and f["raw_detection_rate"] is not None) else None
            d_cov = l["observation_coverage"] - f["observation_coverage"]
            d_det = l["detection_prob"] - f["detection_prob"]
            cat, expl = classify_trend(d_occ, d_raw, d_cov, d_det, float(np.mean([t["uncertainty"] for t in timeline])), float(np.mean([t["effective_effort"] for t in timeline])), len(timeline))
        else:
            d_occ = 0.0; d_raw = None; cat, expl = "Insufficient evidence", "Fewer than 2 waves available."
        out.append({
            "species_id": spid, "name": sp.name, "guild": sp.guild,
            "conservation_weight": sp.conservation_weight,
            "audio_suitability": sp.audio_suitability, "camera_suitability": sp.camera_suitability,
            "delta_occupancy": round(d_occ, 4), "delta_raw_detection": round(d_raw, 4) if d_raw is not None else None,
            "trend_category": cat, "explanation": expl, "timeline": timeline,
        })
    return out


def regional_trends(db: Session, run_id: int) -> list[dict]:
    preds = db.query(GhostPrediction).filter_by(run_id=run_id).all()
    sites = {s.site_id: s for s in db.query(GhostSite).all()}
    habs = defaultdict(list)
    for h in db.query(GhostHabitat).all():
        if h.site_id in sites:
            habs[(sites[h.site_id].region, h.wave)].append(h)

    by_reg = defaultdict(lambda: defaultdict(list))
    for p in preds:
        st = sites.get(p.site_id)
        if st:
            by_reg[st.region][p.wave].append(p)

    out = []
    for reg in sorted(by_reg.keys()):
        waves = sorted(by_reg[reg].keys())
        timeline = []
        for w in waves:
            ps = by_reg[reg][w]
            raws = [x.raw_detection_rate for x in ps if x.raw_detection_rate is not None]
            hs = habs.get((reg, w), [])
            timeline.append({
                "wave": w,
                "estimated_occupancy": round(float(np.mean([x.estimated_occupancy for x in ps])), 4),
                "raw_detection_rate": round(float(np.mean(raws)), 4) if raws else None,
                "detection_prob": round(float(np.mean([x.detection_prob or 0.0 for x in ps])), 4),
                "observation_coverage": round(float(np.mean([x.observation_coverage for x in ps])), 4),
                "uncertainty": round(float(np.mean([x.uncertainty for x in ps])), 4),
                "mean_canopy": round(float(np.mean([h.canopy_fraction for h in hs if h.canopy_fraction is not None])), 4) if any(h.canopy_fraction is not None for h in hs) else None,
                "mean_disturbance": round(float(np.mean([h.disturbance_index for h in hs if h.disturbance_index is not None])), 4) if any(h.disturbance_index is not None for h in hs) else None,
            })
        if len(timeline) >= 2:
            f, l = timeline[0], timeline[-1]
            d_occ = l["estimated_occupancy"] - f["estimated_occupancy"]
            d_raw = (l["raw_detection_rate"] - f["raw_detection_rate"]) if (l["raw_detection_rate"] is not None and f["raw_detection_rate"] is not None) else None
            d_cov = l["observation_coverage"] - f["observation_coverage"]
            d_det = l["detection_prob"] - f["detection_prob"]
            bias_divergence = round(abs((d_raw or 0.0) - d_occ), 4)
            cat, expl = classify_trend(d_occ, d_raw, d_cov, d_det, float(np.mean([t["uncertainty"] for t in timeline])), float(np.mean([t["observation_coverage"] for t in timeline])), len(timeline))
        else:
            d_occ = 0.0; d_raw = None; bias_divergence = 0.0; cat, expl = "Insufficient evidence", "Fewer than 2 waves."
        out.append({
            "region": reg,
            "n_sites": sum(1 for s in sites.values() if s.region == reg),
            "delta_occupancy": round(d_occ, 4),
            "delta_raw_detection": round(d_raw, 4) if d_raw is not None else None,
            "bias_divergence": bias_divergence,
            "high_bias_warning": bias_divergence >= 0.08,
            "trend_category": cat, "explanation": expl, "timeline": timeline,
        })
    return out


def observation_bias_summary(db: Session, run_id: int) -> dict:
    surveys = db.query(GhostSurvey).all()
    preds = db.query(GhostPrediction).filter_by(run_id=run_id).all()
    by_wave = defaultdict(list)
    fw_counts = defaultdict(int)
    mod_counts = defaultdict(int)
    for sv in surveys:
        by_wave[sv.wave].append(sv)
        fw_counts[sv.firmware or "unknown"] += 1
        mod_counts[sv.modality or "unknown"] += 1

    pred_by_wave = defaultdict(list)
    for p in preds:
        pred_by_wave[p.wave].append(p)

    wave_rows = []
    for w in sorted(by_wave.keys()):
        svs = by_wave[w]
        sched = [s.scheduled_minutes for s in svs if s.scheduled_minutes is not None]
        act = [s.active_minutes for s in svs if s.active_minutes is not None]
        ps = pred_by_wave.get(w, [])
        raws = [x.raw_detection_rate for x in ps if x.raw_detection_rate is not None]
        wave_rows.append({
            "wave": w,
            "n_surveys": len(svs),
            "zero_active_surveys": sum(1 for s in svs if (s.active_minutes or 0.0) <= 0),
            "mean_scheduled_min": round(float(np.mean(sched)), 2) if sched else 0.0,
            "mean_active_min": round(float(np.mean(act)), 2) if act else 0.0,
            "active_ratio": round(float(sum(act) / max(sum(sched), 1e-6)), 4) if sched else 0.0,
            "camera_surveys": sum(1 for s in svs if s.modality == "camera"),
            "audio_surveys": sum(1 for s in svs if s.modality == "audio"),
            "mean_noise": round(float(np.mean([s.noise_index for s in svs if s.noise_index is not None])), 3) if any(s.noise_index is not None for s in svs) else None,
            "mean_rain": round(float(np.mean([s.rain_index for s in svs if s.rain_index is not None])), 3) if any(s.rain_index is not None for s in svs) else None,
            "mean_obstruction": round(float(np.mean([s.obstruction_index for s in svs if s.obstruction_index is not None])), 3) if any(s.obstruction_index is not None for s in svs) else None,
            "raw_detection_rate": round(float(np.mean(raws)), 4) if raws else None,
            "estimated_occupancy": round(float(np.mean([x.estimated_occupancy for x in ps])), 4) if ps else None,
        })
    return {
        "by_wave": wave_rows,
        "firmware_distribution": [{"firmware": k, "count": v} for k, v in sorted(fw_counts.items())],
        "modality_distribution": [{"modality": k, "count": v} for k, v in sorted(mod_counts.items())],
    }
