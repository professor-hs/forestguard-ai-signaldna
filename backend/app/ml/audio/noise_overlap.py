"""Environmental-noise categorisation and overlapping-call analysis via transparent signal processing.

These are rule-based spectral heuristics (not a trained model). Each decision returns the evidence that
produced it so it can be audited. They are deliberately conservative: when evidence is weak the result is
'unresolved' rather than forcing a label.
"""
import numpy as np

SR = 16000


def classify_noise(logmel: np.ndarray, power_spec: np.ndarray, descriptors: dict) -> dict:
    """Return noise category scores. Categories: wind, rain, water, insects, human_activity, machinery, biological."""
    freqs = np.linspace(0, SR / 2, power_spec.shape[0])
    total = power_spec.sum() + 1e-12

    def band(lo, hi):
        m = (freqs >= lo) & (freqs < hi)
        return float(power_spec[m].sum() / total)

    low, speech, mid, high = band(0, 300), band(300, 3400), band(1000, 4000), band(4000, 8000)
    flat = descriptors["spectral_flatness"]
    # temporal modulation: how much the frame-energy fluctuates (tonal calls are bursty; wind/rain steadier)
    e = power_spec.sum(0)
    cv = float(np.std(e) / (np.mean(e) + 1e-12))
    # narrowband tonal strength: peak-to-mean ratio of the average spectrum
    avg = power_spec.mean(1)
    tonal = float(np.max(avg) / (np.mean(avg) + 1e-12))
    # steady narrow high-frequency band (insect stridulation) -> energy concentrated in 3-8 kHz with low variation
    scores = {
        "wind": float(np.clip(low * 1.5 + (flat > 0.1) * 0.2 - tonal / 400, 0, 1)),
        "rain": float(np.clip(high * 0.8 + flat * 1.5 - cv * 0.15, 0, 1)) if flat > 0.05 else 0.0,
        "water": float(np.clip(mid * 0.6 + flat * 1.2 - cv * 0.1, 0, 1)) if flat > 0.05 else 0.0,
        "insects": float(np.clip(band(3000, 8000) * 1.2 - cv * 0.15 + (tonal > 40) * 0.2, 0, 1)),
        "human_activity": float(np.clip(speech * 0.8 + (cv > 1.0) * 0.1 - flat, 0, 1) * (descriptors["median_pitch_hz"] < 400)),
        "machinery": float(np.clip(low * 1.1 + (cv < 0.5) * 0.3 + (tonal > 80) * 0.2 - 0.1, 0, 1)),
        "biological": float(np.clip((1 - flat * 4) * 0.5 + (cv > 0.8) * 0.3 + (descriptors["active_frame_ratio"] > 0.3) * 0.1
                                    + (tonal > 25) * 0.2, 0, 1)),
    }
    best = max(scores, key=scores.get)
    ordered = sorted(scores.values(), reverse=True)
    margin = ordered[0] - ordered[1]
    verdict = best if (ordered[0] >= 0.35 and margin >= 0.05) else "unresolved"
    return {"scores": scores, "verdict": verdict, "margin": margin,
            "evidence": {"low_band_energy": low, "speech_band_energy": speech, "high_band_energy": high,
                         "spectral_flatness": flat, "temporal_energy_cv": cv, "tonal_peak_ratio": tonal},
            "method": "rule-based spectral heuristics (transparent, not a trained model)"}


def overlap_analysis(logmel: np.ndarray, hop=256) -> dict:
    """Detect time regions where several distinct frequency bands are simultaneously active.
    Not source separation: reports candidate overlapping regions only."""
    n_bands = 8
    bands = np.array_split(logmel, n_bands, axis=0)
    energy = np.stack([b.mean(0) for b in bands])             # (bands, frames)
    thr = np.percentile(energy, 75, axis=1, keepdims=True)
    active = energy > thr + 3.0                                # +3 dB over band's 75th percentile
    n_active = active.sum(0)
    overlap_frames = n_active >= 3
    regions, start = [], None
    for i, v in enumerate(overlap_frames):
        if v and start is None: start = i
        if not v and start is not None:
            if i - start >= 4: regions.append((start, i))
            start = None
    if start is not None and len(overlap_frames) - start >= 4: regions.append((start, len(overlap_frames)))
    fps = SR / hop
    out = [{"start_s": round(a / fps, 3), "end_s": round(b / fps, 3),
            "active_bands": [int(k) for k in np.where(active[:, a:b].mean(1) > 0.5)[0]]} for a, b in regions[:25]]
    return {"overlap_regions": out, "overlap_fraction": float(overlap_frames.mean()),
            "method": "multi-band simultaneous activity detection; source separation NOT performed",
            "separation": "not_performed"}
