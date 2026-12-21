"""Final functional verification tests (Tests 1, 2, 3, Ecological Plausibility, and Human Review).
Uses synthetic audio/image test signals in an isolated temporary DB (explicitly labelled synthetic).
"""
import hashlib
import io
import os
import tempfile
import numpy as np
import soundfile as sf
from PIL import Image

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/verify.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["MODEL_DIR"] = f"{_tmp}/models"
os.environ["REPORT_DIR"] = f"{_tmp}/reports"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

SR = 16000


def _wav(f0, pulses=6, seed=0):
    rng = np.random.default_rng(seed)
    t = np.linspace(0, 2.0, SR * 2, endpoint=False)
    env = (np.sin(2 * np.pi * pulses * t / 2.0) > 0.3).astype(float)
    y = 0.4 * env * np.sin(2 * np.pi * (f0 + 120 * np.sin(2 * np.pi * 4 * t)) * t) + 0.005 * rng.standard_normal(len(t))
    b = io.BytesIO(); sf.write(b, y.astype(np.float32), SR, format="WAV"); b.seek(0); return b


def _noise_wav(seed=0):
    rng = np.random.default_rng(seed)
    b = io.BytesIO(); sf.write(b, (0.25 * rng.standard_normal(SR * 2)).astype(np.float32), SR, format="WAV"); b.seek(0); return b


def _img(color, stripe=0, blur=False):
    arr = np.zeros((224, 224, 3), dtype=np.uint8)
    arr[:, :] = color
    if not blur:
        for i in range(0, 224, max(stripe, 8)):
            arr[i:i + 4, :] = [255 - c for c in color]
            arr[:, i:i + 4] = [255 - c for c in color]
    b = io.BytesIO(); Image.fromarray(arr).save(b, format="PNG"); b.seek(0); return b


def test_multimodal_resilience_conflict_spectrograms_plausibility_and_review():
    with TestClient(app) as c:
        # Build reference prototypes for two synthetic species (Audio + Image)
        for i in range(4):
            c.post("/api/observations/upload",
                   files={"audio": (f"a{i}.wav", _wav(2400 + i * 5, 6, i), "audio/wav"),
                          "image": (f"a{i}.png", _img([30, 180, 60], 14), "image/png")},
                   data={"label": "Synth alpha", "lat": "11.41", "lon": "76.70", "habitat": "shola", "source": "test-synthetic"})
            c.post("/api/observations/upload",
                   files={"audio": (f"b{i}.wav", _wav(4500 + i * 5, 8, 20 + i), "audio/wav"),
                          "image": (f"b{i}.png", _img([200, 50, 40], 24), "image/png")},
                   data={"label": "Synth beta", "lat": "11.42", "lon": "76.71", "habitat": "grassland", "source": "test-synthetic"})

        # Test 1A + 2C: Audio + Image AGREE (Synth alpha)
        r_agree = c.post("/api/ai/analyze/multimodal",
                         files={"audio": ("agree.wav", _wav(2408, 6, 99), "audio/wav"),
                                "image": ("agree.png", _img([30, 180, 60], 14), "image/png")},
                         data={"lat": "11.41", "lon": "76.70", "habitat": "shola", "source": "test-synthetic"})
        assert r_agree.status_code == 201
        oa = r_agree.json()
        assert oa["category"] == "known" and oa["predicted_species"] == "Synth alpha"
        assert set(oa["modalities"]) == {"audio", "image"}
        assert oa["analysis"]["ecological_plausibility"]["status"] == "plausible"

        # Test 2D: Audio + Image CONFLICT (Audio=Synth alpha, Image=Synth beta)
        r_conf = c.post("/api/ai/analyze/multimodal",
                        files={"audio": ("conf.wav", _wav(2408, 6, 101), "audio/wav"),
                               "image": ("conf.png", _img([200, 50, 40], 24), "image/png")},
                        data={"lat": "25.0", "lon": "90.0", "habitat": "desert", "source": "test-synthetic"})
        assert r_conf.status_code == 201
        oc = r_conf.json()
        assert oc["category"] == "ambiguous"
        assert "disagree" in oc["analysis"]["decision"]["reason"].lower()
        assert "audio" in oc["analysis"]["decision"]["per_modality"] and "image" in oc["analysis"]["decision"]["per_modality"]
        # Unusual ecological context flagged for review
        assert oc["analysis"]["ecological_plausibility"]["status"] == "unusual_context_review"

        # Test 1C + 2A: Audio-only environmental noise
        r_noise = c.post("/api/ai/analyze/audio", files={"audio": ("wind.wav", _noise_wav(7), "audio/wav")})
        assert r_noise.status_code == 201
        on = r_noise.json()
        assert "image" in on["analysis"]["decision"]["modalities_missing"]
        assert on["category"] in ("noise", "unfamiliar", "ambiguous")

        # Test 2B + Partial/Blurred Image -> INSUFFICIENT VISUAL EVIDENCE
        r_blur = c.post("/api/ai/analyze/image", files={"image": ("blur.png", _img([120, 120, 120], blur=True), "image/png")})
        assert r_blur.status_code == 201
        ob = r_blur.json()
        assert ob["quality"]["image"]["insufficient_visual_evidence"] is True
        assert "INSUFFICIENT VISUAL EVIDENCE" in ob["quality"]["image"]["insufficient_reason"]

        # Corrupted audio & corrupted image fail gracefully (never fabricate prediction)
        assert c.post("/api/ai/analyze/audio", files={"audio": ("bad.wav", io.BytesIO(b"not-a-wav"), "audio/wav")}).json()["status"] == "failed"
        assert c.post("/api/ai/analyze/image", files={"image": ("bad.png", io.BytesIO(b"not-a-png"), "image/png")}).json()["status"] == "failed"

        # Test 3.1: Real spectrograms differ for two distinct recordings
        spec_a = c.get(f"/api/files/spectrogram/{oa['id']}").content
        spec_n = c.get(f"/api/files/spectrogram/{on['id']}").content
        assert spec_a[:8] == b"\x89PNG\r\n\x1a\n" and spec_n[:8] == b"\x89PNG\r\n\x1a\n"
        assert hashlib.sha256(spec_a).hexdigest() != hashlib.sha256(spec_n).hexdigest()

        # Test 5.3 Human Review: preserves original model prediction untouched
        rev = c.post("/api/reviews", json={"observation_id": oc["id"], "reviewer": "Dr. Rao", "decision": "unresolved", "notes": "Needs second camera angle"})
        assert rev.status_code == 201
        assert rev.json()["original_model_category"] == "ambiguous"
        assert c.get(f"/api/observations/{oc['id']}").json()["category"] == "ambiguous"
        assert c.get(f"/api/reviews?observation_id={oc['id']}").json()["total"] == 1
