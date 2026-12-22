"""Real audio preprocessing + feature extraction (librosa when available, scipy/soundfile fallback for serverless)."""
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import signal, fft as sp_fft
import soundfile as sf

try:
    import librosa  # type: ignore
except ImportError:
    librosa = None

try:
    import cv2  # type: ignore
except ImportError:
    cv2 = None

SR = 16000
N_MFCC = 20
N_MELS = 64
FEATURE_CONFIG = {
    "sr": SR, "n_mfcc": N_MFCC, "n_mels": N_MELS, "n_fft": 1024, "hop": 256,
    "backbone": "handcrafted-acoustic-v1",
    "components": ["mfcc_mean/std", "delta_mfcc_mean", "spectral(centroid,bandwidth,rolloff,flatness,zcr)",
                   "log-mel band means (16)", "pitch stats", "onset rhythm"],
}


class InvalidAudio(Exception):
    pass


def load_audio(path: str):
    try:
        if librosa is not None:
            y, _ = librosa.load(path, sr=SR, mono=True)
        else:
            y, sr0 = sf.read(path, always_2d=False)
            if y.ndim > 1:
                y = y.mean(axis=1)
            y = y.astype(np.float32)
            if sr0 != SR and y.size > 0:
                n_out = max(1, int(round(len(y) * SR / sr0)))
                y = signal.resample(y, n_out).astype(np.float32)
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


def _mel_filterbank(n_fft: int, sr: int, n_mels: int) -> np.ndarray:
    def hz_to_mel(hz): return 2595.0 * np.log10(1.0 + hz / 700.0)
    def mel_to_hz(m): return 700.0 * (10.0 ** (m / 2595.0) - 1.0)
    mels = np.linspace(hz_to_mel(0), hz_to_mel(sr / 2), n_mels + 2)
    bins = np.floor((n_fft + 1) * mel_to_hz(mels) / sr).astype(int)
    fb = np.zeros((n_mels, n_fft // 2 + 1), dtype=float)
    for m in range(1, n_mels + 1):
        a, b, c = bins[m - 1], bins[m], bins[m + 1]
        for k in range(a, b):
            fb[m - 1, k] = (k - a) / max(b - a, 1)
        for k in range(b, c):
            fb[m - 1, k] = (c - k) / max(c - b, 1)
    return fb


def _save_spectrogram(logmel: np.ndarray, spec_path: Path):
    norm = ((logmel - logmel.min()) / (np.ptp(logmel) + 1e-9) * 255).astype(np.uint8)[::-1]
    w = min(max(norm.shape[1], 1), 800)
    if cv2 is not None:
        img = cv2.applyColorMap(cv2.resize(norm, (w, 192)), cv2.COLORMAP_VIRIDIS)
        cv2.imwrite(str(spec_path), img)
    else:
        # Pure-PIL viridis-like false-colour PNG
        im = Image.fromarray(norm, mode="L").resize((w, 192))
        arr = np.array(im, dtype=np.float32) / 255.0
        rgb = np.stack([
            np.clip(arr * 1.4 - 0.2, 0, 1),
            np.clip(np.sin(arr * np.pi * 0.9), 0, 1),
            np.clip(0.55 - arr * 0.5, 0, 1),
        ], axis=-1)
        Image.fromarray((rgb * 255).astype(np.uint8), mode="RGB").save(str(spec_path))


def extract(path: str, derived_dir: Path, stem: str) -> dict:
    y = load_audio(path)
    q = quality_report(y)
    if q["rms"] < 1e-5:
        raise InvalidAudio("Silent recording (no signal)")
    y = y[: SR * 120]

    if librosa is not None:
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
    else:
        freqs, _, Z = signal.stft(y, fs=SR, nperseg=1024, noverlap=768)
        S = np.abs(Z) ** 2
        mag = np.sqrt(S) + 1e-12
        fb = _mel_filterbank(1024, SR, N_MELS)
        mel = fb @ S
        logmel = 10.0 * np.log10(np.maximum(mel, 1e-10) / max(float(mel.max()), 1e-10))
        mfcc = sp_fft.dct(logmel, axis=0, norm="ortho")[:N_MFCC]
        dmfcc = np.diff(mfcc, axis=1, prepend=mfcc[:, :1])
        msum = mag.sum(0)
        cent = (freqs[:, None] * mag).sum(0) / msum
        bw = np.sqrt((((freqs[:, None] - cent[None, :]) ** 2) * mag).sum(0) / msum)
        csum = np.cumsum(mag, axis=0)
        roll = freqs[np.argmax(csum >= 0.85 * msum[None, :], axis=0)]
        flat = np.exp(np.mean(np.log(mag), axis=0)) / (np.mean(mag, axis=0) + 1e-12)
        zcr = np.array([float(np.mean(np.abs(np.diff(np.sign(y[i:i + 1024]))) > 0)) for i in range(0, max(len(y) - 1024, 1), 256)])
        rms_f = np.sqrt(S.mean(0))
        act_mask = rms_f > np.percentile(rms_f, 60)
        dom_f = freqs[np.argmax(S, axis=0)]
        voiced = dom_f[act_mask] if act_mask.any() else dom_f
        pitch = [float(np.median(voiced)), float(np.std(voiced)), float(np.mean(act_mask))]
        onset_env = np.maximum(np.diff(logmel.mean(0), prepend=logmel.mean(0)[0]), 0.0)
        onset_rate = float(np.sum(onset_env > np.percentile(onset_env, 85)) / max(len(y) / SR, 1e-3))
        rhythm_peak = 0.0

    bands = np.array_split(logmel, 16, axis=0)
    band_means = [float(b.mean()) for b in bands]

    vec = np.concatenate([
        mfcc.mean(1), mfcc.std(1), dmfcc.mean(1),
        [cent.mean(), cent.std(), bw.mean(), bw.std(), roll.mean(), roll.std(), flat.mean(), flat.std(), zcr.mean(), zcr.std()],
        band_means, pitch, [onset_rate, rhythm_peak],
    ]).astype(float)
    vec = np.nan_to_num(vec)

    env = np.abs(y[: len(y) // 400 * 400]).reshape(-1, max(len(y) // 400, 1)).max(1)[:400] if len(y) >= 400 else np.abs(y)
    derived_dir.mkdir(parents=True, exist_ok=True)
    spec_path = derived_dir / f"{stem}_spec.png"
    _save_spectrogram(logmel, spec_path)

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
