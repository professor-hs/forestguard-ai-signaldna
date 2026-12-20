"""End-to-end backend tests using SYNTHETIC test signals (generated in-memory, never stored as wildlife observations
outside the temporary test database)."""
import io
import os
import tempfile
import numpy as np
import soundfile as sf
from PIL import Image

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["MODEL_DIR"] = f"{_tmp}/models"
os.environ["REPORT_DIR"] = f"{_tmp}/reports"
os.environ["ADAPTION_API_KEY"] = ""

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

SR = 16000


def tone_wav(f0, dur=2.0, pulses=4, noise=0.01, seed=0):
    rng = np.random.default_rng(seed)
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    env = (np.sin(2 * np.pi * pulses * t / dur) > 0).astype(float)
    y = 0.4 * env * np.sin(2 * np.pi * (f0 + 80 * np.sin(2 * np.pi * 3 * t)) * t) + noise * rng.standard_normal(len(t))
    b = io.BytesIO(); sf.write(b, y.astype(np.float32), SR, format="WAV"); b.seek(0); return b


def noise_wav(seed=0):
    rng = np.random.default_rng(seed)
    b = io.BytesIO(); sf.write(b, (0.2 * rng.standard_normal(SR * 2)).astype(np.float32), SR, format="WAV"); b.seek(0); return b


def png(seed=0, blur=False):
    rng = np.random.default_rng(seed)
    a = (rng.random((256, 256, 3)) * 255).astype(np.uint8)
    b = io.BytesIO(); Image.fromarray(a).save(b, format="PNG"); b.seek(0); return b


def test_health_and_status():
    with TestClient(app) as c:
        assert c.get("/api/health").json()["status"] == "ok"
        s = c.get("/api/system/status").json()
        assert "counts" in s


def test_upload_validation():
    with TestClient(app) as c:
        r = c.post("/api/observations/upload", files={"audio": ("x.txt", io.BytesIO(b"hello"), "text/plain")})
        assert r.status_code == 415
        r = c.post("/api/observations/upload", data={"lat": "95", "lon": "10"})
        assert r.status_code == 422


def test_full_pipeline_unknown_cluster_dossier_pdf():
    with TestClient(app) as c:
        # known species A and B (labelled test signals), several independent recordings each
        for i in range(5):
            for lab, f0 in (("Testus alpha", 2000), ("Testus beta", 4500)):
                r = c.post("/api/observations/upload", files={"audio": (f"{lab}{i}.wav", tone_wav(f0 + i * 10, seed=i), "audio/wav")},
                           data={"label": lab, "lat": "11.4", "lon": "76.7", "observed_at": "2025-01-0%d" % (i + 1), "license": "CC0", "source": "test-synthetic"})
                assert r.status_code == 201, r.text
                assert r.json()["observation"]["modalities"] == ["audio"]
        # unfamiliar repeated pattern (different spectral signature), 4 independent recordings at 2 locations
        for i in range(4):
            r = c.post("/api/observations/upload", files={"audio": (f"u{i}.wav", tone_wav(7000 + i * 15, pulses=12, seed=50 + i), "audio/wav")},
                       data={"lat": str(11.4 + i % 2 * 0.1), "lon": "76.7", "observed_at": "2025-02-1%d" % i, "source": "test-synthetic"})
            assert r.status_code == 201
        # noise
        r = c.post("/api/observations/upload", files={"audio": ("n.wav", noise_wav(), "audio/wav")})
        assert r.status_code == 201
        # image-only and metadata-only
        assert c.post("/api/ai/analyze/image", files={"image": ("a.png", png(1), "image/png")}).status_code == 201
        r = c.post("/api/observations/upload", data={"lat": "11.5", "lon": "76.6", "habitat": "shola"})
        assert r.status_code == 201 and r.json()["observation"]["category"] in ("unclassified", None)

        c.post("/api/ai/detect-unknown", json={})
        cats = {o["category"] for o in c.get("/api/observations?page_size=100").json()["items"]}
        assert "known" in cats or "unfamiliar" in cats or "ambiguous" in cats
        job = c.post("/api/ai/cluster", json={"eps": 0.6, "min_samples": 2}).json()["job_id"]
        import time
        for _ in range(60):
            j = c.get(f"/api/training/jobs/{job}").json()
            if j["status"] in ("completed", "failed"): break
            time.sleep(0.5)
        assert j["status"] == "completed", j
        ds = c.get("/api/discoveries").json()
        assert ds["total"] >= 1
        cid = ds["items"][0]["id"]
        assert ds["items"][0]["code"].startswith("UNKNOWN-")
        d = c.get(f"/api/discoveries/{cid}/dossier").json()
        assert "NOT a scientifically verified" in d["disclaimer"] or "NOT" in d["disclaimer"]
        assert d["14_missing_evidence"] and d["15_recommended_investigation"]
        assert c.get(f"/api/discoveries/{cid}/export?format=json").status_code == 200
        pdf = c.get(f"/api/discoveries/{cid}/export?format=pdf")
        assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
        rep = c.post("/api/reports/generate", json={}).json()
        assert c.get(f"/api/reports/{rep['id']}/download").content[:4] == b"%PDF"


def test_training_group_split_and_metrics():
    with TestClient(app) as c:
        for i in range(8):
            for lab, f0 in (("Testus alpha", 2000), ("Testus beta", 4500)):
                c.post("/api/observations/upload", files={"audio": (f"t{lab}{i}.wav", tone_wav(f0 + i * 7, seed=100 + i), "audio/wav")}, data={"label": lab, "source": "test-synthetic"})
        jid = c.post("/api/training/audio", json={"epochs": 100}).json()["job_id"]
        import time
        for _ in range(120):
            j = c.get(f"/api/training/jobs/{jid}").json()
            if j["status"] in ("completed", "failed"): break
            time.sleep(0.5)
        assert j["status"] == "completed", j
        m = c.get(f"/api/models/{j['model_id']}/metrics").json()
        assert any(x["split"] == "test" for x in m["metrics"])
        assert j["result"]["warnings"], "small-data warning must be present"


def test_adaption_not_connected_is_honest():
    with TestClient(app) as c:
        s = c.get("/api/adaption/status").json()
        assert s["connected"] is False and s["state"] == "CONNECT ADAPTION ACCOUNT"
        r = c.get("/api/adaption/datasets/abc/status")
        assert r.status_code == 401
        prep = c.post("/api/adaption/datasets/prepare").json()
        assert prep["rows"] > 0 and prep["by_type"].get("guidance")
        r = c.post("/api/adaption/datasets/create", json={})
        assert r.status_code == 401   # never simulates a successful upload
