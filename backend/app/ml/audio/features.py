"""Real audio preprocessing + feature extraction (librosa). Original files are never modified."""
from pathlib import Path
import numpy as np
import librosa
import cv2

SR = 16000
N_MFCC = 20
N_MELS = 64
FEATURE_CONFIG = {"sr": SR, "n_mfcc": N_MFCC, "n_mels": N_MELS, "n_fft": 1024, "hop": 256,
                  "backbone": "handcrafted-acoustic-v1",
                  "components": ["mfcc_mean/std", "delta_mfcc_mean", "spectral(centroid,bandwidth,rolloff,flatness,zcr)",
                                 "log-mel band means (16)", "yin pitch stats", "onset rhythm"]}


class InvalidAudio(Exception):
    pass


def load_audio(path: str):
    try:
        y, _ = librosa.load(path, sr=SR, mono=True)   # mono + resample to 16 kHz
    except Exception as e:
        raise InvalidAudio(f"Cannot decode audio: {e}")
    if y.size == 0:
        raise InvalidAudio("Empty recording")
    return y


def quality_report(y: np.ndarray) -> dict:
    dur = len(y) / SR
    rms = float(np.sqrt(np.mean(y ** 2)))
    clip = float(np.mean(np.abs(y) >= 0.99))
    peak = float(np.max(np.abs(y)))
    noise_floor = float(np.percentile(np.abs(y), 10))
    snr = float(20 * np.log10((rms + 1e-9) / (noise_floor + 1e-9)))
    issues = []
    if dur < 0.5: issues.append("very_short")
    if rms < 1e-4: issues.append("near_silent")
    if clip > 0.005: issues.append("clipping")
    if snr < 6: issues.append("low_snr")
    score = float(np.clip(1.0 - 0.4 * (clip > 0.005) - 0.3 * (rms < 1e-3) - 0.2 * (snr < 6) - 0.2 * (dur < 1.0), 0, 1))
    return {"duration_s": round(dur, 3), "rms": rms, "peak": peak, "clipping_fraction": clip,
            "snr_proxy_db": snr, "issues": issues, "quality_score": score}


def extract(path: str, derived_dir: Path, stem: str) -> dict:
    y = load_audio(path)
    q = quality_report(y)
    if q["rms"] < 1e-5:
        raise InvalidAudio("Silent recording (no signal)")
    y = y[: SR * 120]  # cap analysis at 2 minutes
    S = np.abs(librosa.stft(y, n_fft=1024, hop_length=256)) ** 2
    mel = librosa.feature.melspectrogram(S=S, sr=SR, n_mels=N_MELS)
    logmel = librosa.power_to_db(mel, ref=np.max)
    mfcc = librosa.feature.mfcc(S=logmel, n_mfcc=N_MFCC)
    dmfcc = librosa.feature.delta(mfcc) if mfcc.shape[1] >= 9 else np.zeros_like(mfcc)
    cent = librosa.feature.spectral_centroid(S=np.sqrt(S), sr=SR)[0]
    bw = librosa.feature.spectral_bandwidth(S=np.sqrt(S), sr=SR)[0]
    roll = librosa.feature.spectral_rolloff(S=np.sqrt(S), sr=SR)[0]
    flat = librosa.feature.spectral_flatness(S=np.sqrt(S))[0]
    zcr = librosa.feature.zero_crossing_rate(y, frame_length=1024, hop_length=256)[0]
    try:
        f0 = librosa.yin(y, fmin=100, fmax=7500, sr=SR, frame_length=1024, hop_length=256)
        act = librosa.feature.rms(y=y, frame_length=1024, hop_length=256)[0][: len(f0)]
        voiced = f0[act > np.percentile(act, 60)]
        pitch = [float(np.median(voiced)), float(np.std(voiced)), float(np.mean(act > np.percentile(act, 60)))]
    except Exception:
        pitch = [0.0, 0.0, 0.0]
    onset_env = librosa.onset.onset_strength(S=logmel, sr=SR, hop_length=256)
    onsets = librosa.onset.onset_detect(onset_envelope=onset_env, sr=SR, hop_length=256)
    onset_rate = float(len(onsets) / max(len(y) / SR, 1e-3))
    ac = librosa.autocorrelate(onset_env - onset_env.mean(), max_size=200) if onset_env.size > 10 else np.zeros(2)
    rhythm_peak = float(np.argmax(ac[5:]) + 5) * 256 / SR if ac.size > 10 else 0.0
    bands = np.array_split(logmel, 16, axis=0)
    band_means = [float(b.mean()) for b in bands]

    vec = np.concatenate([
        mfcc.mean(1), mfcc.std(1), dmfcc.mean(1),
        [cent.mean(), cent.std(), bw.mean(), bw.std(), roll.mean(), roll.std(), flat.mean(), flat.std(), zcr.mean(), zcr.std()],
        band_means, pitch, [onset_rate, rhythm_peak],
    ]).astype(float)
    vec = np.nan_to_num(vec)

    # waveform envelope + spectrogram image (derived artefacts; original untouched)
    env = np.abs(y[: len(y) // 400 * 400]).reshape(-1, max(len(y) // 400, 1)).max(1)[:400] if len(y) >= 400 else np.abs(y)
    img = ((logmel - logmel.min()) / (np.ptp(logmel) + 1e-9) * 255).astype(np.uint8)[::-1]
    img = cv2.applyColorMap(cv2.resize(img, (min(img.shape[1], 800), 192)), cv2.COLORMAP_VIRIDIS)
    derived_dir.mkdir(parents=True, exist_ok=True)
    spec_path = derived_dir / f"{stem}_spec.png"
    cv2.imwrite(str(spec_path), img)

    descriptors = {
        "spectral_centroid_hz": float(cent.mean()), "spectral_bandwidth_hz": float(bw.mean()),
        "spectral_rolloff_hz": float(roll.mean()), "spectral_flatness": float(flat.mean()),
        "zero_crossing_rate": float(zcr.mean()), "median_pitch_hz": pitch[0], "pitch_std_hz": pitch[1],
        "active_frame_ratio": pitch[2], "onset_rate_per_s": onset_rate, "rhythm_period_s": rhythm_peak,
        "dominant_band_index": int(np.argmax(band_means)),
    }
    return {"vector": vec.tolist(), "quality": q, "descriptors": descriptors,
            "waveform_env": [round(float(v), 4) for v in env[:400]], "spectrogram_png": str(spec_path),
            "logmel": logmel, "power_spec": S, "config": FEATURE_CONFIG}
