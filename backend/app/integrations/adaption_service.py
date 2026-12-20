"""Adaption AI integration - official `adaption` Python SDK (client.datasets.*, client.autoscientist.*).

Verified against adaption==0.21.0 method signatures and https://docs.adaptionlabs.ai quickstarts.
No call is simulated: every function either returns the real API response or raises AdaptionError with the real message.
Credentials: ADAPTION_API_KEY (backend environment only).
"""
import csv
import json
from datetime import datetime
from pathlib import Path
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.tables import (AdaptionActivity, Observation, UnknownCluster, DiscoveryDossier, Species, TaxonomicReference,
                               ModelRegistry)


class AdaptionError(Exception):
    def __init__(self, message, status=None, kind="error"):
        super().__init__(message); self.status, self.kind = status, kind


def _client():
    key = settings.adaption_api_key
    if not key:
        raise AdaptionError("CONNECT ADAPTION ACCOUNT: ADAPTION_API_KEY is not set in the backend environment.", 401, "not_connected")
    from adaption import Adaption
    return Adaption(api_key=key)


def _dump(o):
    if o is None: return None
    if hasattr(o, "model_dump"): return o.model_dump(mode="json")
    return o


def call(fn, *a, **kw):
    """Run an SDK call, translating failures into AdaptionError carrying the real upstream message."""
    import adaption
    try:
        return fn(*a, **kw)
    except AdaptionError:
        raise
    except adaption.APIStatusError as e:
        body = getattr(e, "body", None)
        raise AdaptionError(f"{getattr(e, 'message', str(e))} | {json.dumps(body, default=str)[:600] if body else ''}", getattr(e, "status_code", None), "api")
    except adaption.APIConnectionError as e:
        raise AdaptionError(f"Cannot reach Adaption API: {e}", None, "connection")
    except Exception as e:  # SDK validation errors etc. are surfaced verbatim
        raise AdaptionError(f"{type(e).__name__}: {e}", None, "sdk")


def log(db: Session, stage, status, dataset_id=None, experiment_id=None, detail=None, error=None):
    a = AdaptionActivity(stage=stage, status=status, dataset_id=dataset_id, experiment_id=experiment_id, detail=detail or {}, error=error)
    db.add(a); db.commit(); return a


def status(db: Session):
    if not settings.adaption_api_key:
        return {"connected": False, "state": "CONNECT ADAPTION ACCOUNT", "message": "ADAPTION_API_KEY not set in backend environment.", "sdk": _sdk_version()}
    try:
        c = _client()
        page = call(c.datasets.list, limit=1)       # cheapest authenticated call
        return {"connected": True, "state": "CONNECTED", "sdk": _sdk_version(), "message": "Authenticated against the Adaption API.",
                "credits": None, "credits_note": "Credit balance is only shown when the API returns it; estimates are shown per launched job."}
    except AdaptionError as e:
        return {"connected": False, "state": "AUTH_ERROR" if e.status in (401, 403) else "ERROR", "message": str(e), "sdk": _sdk_version()}


def _sdk_version():
    try:
        import importlib.metadata as md; return md.version("adaption")
    except Exception: return None


# ---------------------------------------------------------------- 1. dataset preparation
GENERATED_POLICY_EXAMPLES = [
    ("How should an unfamiliar acoustic signature that does not match any known species prototype be reported?",
     "Report it as an unconfirmed pattern candidate with a temporary identifier, list the evidence (number of independent recordings, locations, signal quality), state the novelty and reliability scores, and recommend verification by a taxonomist. Never state that a new species has been discovered."),
    ("A recording has strong broadband energy, high spectral flatness and little tonal structure. How should it be categorised?",
     "Broadband, flat spectra with weak tonal peaks indicate environmental noise such as rain, wind or flowing water rather than a vocalisation. Categorise it as environmental noise and exclude it from unknown-species clustering."),
    ("An audio classifier and an image classifier disagree on the species for one observation. What should the system output?",
     "Output an ambiguous observation, preserve both modality predictions, record which modalities contributed, and do not force a single class. Request additional evidence."),
    ("An observation has no image. Should the absence of an image lower the novelty score?",
     "No. Missing modalities are not negative evidence. Score only the available modalities and record the missing modality in the result."),
    ("What does a high novelty score mean in an open-set recognition system?",
     "It means the observation is far, in the calibrated embedding space, from every known-species prototype. It does not prove taxonomic novelty; it may reflect poor recording quality, an unusual variant of a known species, or an unrepresented species in the reference library."),
    ("Why are weather conditions attached to observations?",
     "Weather provides ecological context, for example rain affecting acoustic noise. It cannot be used as evidence for species identity."),
    ("How are recordings split between training, validation and test sets?",
     "Splits are made by original recording or observation group so segments of one recording never appear in both training and test data, preventing data leakage."),
    ("What evidence increases the reliability of an unknown cluster?",
     "More independent recordings, multiple locations, longer time span, good signal quality, availability of both audio and image evidence, and high within-cluster similarity."),
]


def _fmt(v, nd=1):
    return "n/a" if v is None else f"{v:.{nd}f}"


def build_training_rows(db: Session):
    """Instruction/response rows. Real measured values come from analysed observations; every row carries provenance."""
    rows = []
    for o in db.query(Observation).filter(Observation.status == "analyzed").all():
        a, q = o.analysis or {}, o.quality or {}
        d = a.get("audio_descriptors")
        ctx = f"Location: {'unknown' if o.lat is None else f'{o.lat:.4f},{o.lon:.4f}'}; habitat: {o.habitat or 'not recorded'}; date: {o.observed_at.date() if o.observed_at else 'not recorded'}; modalities: {', '.join(o.modalities or []) or 'none'}."
        if d:
            desc = (f"Acoustic descriptors: spectral centroid {_fmt(d['spectral_centroid_hz'], 0)} Hz, bandwidth {_fmt(d['spectral_bandwidth_hz'], 0)} Hz, "
                    f"median pitch {_fmt(d['median_pitch_hz'], 0)} Hz, spectral flatness {d['spectral_flatness']:.3f}, onset rate {d['onset_rate_per_s']:.2f}/s, "
                    f"active-frame ratio {d['active_frame_ratio']:.2f}.")
        else:
            desc = "No audio descriptors are available for this observation."
        if q.get("image"):
            desc += f" Image quality score {q['image']['quality_score']:.2f}, blur {q['image']['blur_laplacian_var']:.0f}, obstruction {q['image']['obstruction_score']:.2f}."
        dec = a.get("decision") or {}
        cat = o.category or "unclassified"
        if cat == "known":
            etype, resp = "known_species", (f"The measured features are consistent with {o.predicted_species} (confidence {_fmt(o.confidence, 2)}, novelty {_fmt(o.novelty_score, 2)}). "
                                            f"{dec.get('reason', '')} This is a model-based match to the reference prototypes, not a taxonomic certification.")
        elif cat == "ambiguous":
            etype, resp = "ambiguous", f"The observation is ambiguous. {dec.get('reason', '')} Closest known species by prototype similarity: {o.predicted_species or 'undetermined'}. More evidence is required before assigning a species."
        elif cat == "noise":
            etype, resp = "environmental_noise", f"The spectral evidence points to environmental noise ({o.noise_type}). {dec.get('reason', '')} It should not be treated as an animal vocalisation."
        elif cat == "unfamiliar":
            etype, resp = "unknown_pattern", f"This observation is unfamiliar relative to the reference library (novelty {_fmt(o.novelty_score, 2)}). {dec.get('reason', '')} It is an unconfirmed candidate for investigation, not an identified species."
        else:
            etype, resp = "unclassified", f"No comparison with known species was possible. {dec.get('reason', '')}"
        prov = "real_observation" + ("_DEMO" if o.is_demo else "") + (f"_label_verified_by_source:{o.source}" if o.label else "_unlabelled")
        rows.append({"instruction": f"Interpret this biodiversity observation and state how confident the evidence is.\n{ctx}\n{desc}",
                     "response": resp, "example_type": etype, "provenance": prov, "source_ref": f"observation:{o.id}"})
    for c in db.query(UnknownCluster).filter_by(status="active").all():
        dos = db.query(DiscoveryDossier).filter_by(cluster_id=c.id).first()
        if not dos: continue
        p = dos.content["priority"]["components"]; st = dos.content["cluster_stats"]
        rows.append({"instruction": f"Summarise the investigation priority of cluster {c.code}: {c.size} observations, {st['distinct_recordings']} independent recordings, "
                                    f"{st['n_locations']} locations, novelty {_fmt(p['novelty'], 2)}, recurrence {_fmt(p['recurrence'], 2)}, reliability {_fmt(p['reliability'], 2)}.",
                     "response": f"{c.code} has a priority score of {c.priority:.2f}. Missing evidence: {'; '.join(dos.content['14_missing_evidence']) or 'none flagged'}. "
                                 f"Recommended actions: {' '.join(dos.content['15_recommended_investigation'][:3])} This is an unconfirmed pattern candidate and not a verified new species.",
                     "example_type": "unknown_pattern_investigation", "provenance": "computed_from_dossier", "source_ref": f"cluster:{c.code}"})
    for sp in db.query(Species).all():
        t = sp.taxonomy or {}
        if t.get("family") or t.get("order"):
            rows.append({"instruction": f"Give the taxonomic placement of {sp.scientific_name} for a biodiversity reference record.",
                         "response": f"{sp.scientific_name}: " + ", ".join(f"{k} {t[k]}" for k in ("kingdom", "phylum", "class", "order", "family", "genus") if t.get(k)) + ". Source: GBIF Backbone Taxonomy.",
                         "example_type": "species_reference", "provenance": "gbif_reference", "source_ref": f"species:{sp.id}"})
    for q, a in GENERATED_POLICY_EXAMPLES:
        rows.append({"instruction": q, "response": a, "example_type": "guidance", "provenance": "GENERATED_policy_template (not a real observation)", "source_ref": "template"})
    return rows


def prepare_dataset(db: Session, name=None):
    rows = build_training_rows(db)
    out_dir = settings.upload_dir / "adaption"; out_dir.mkdir(exist_ok=True, parents=True)
    stamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    path = out_dir / f"signaldna_training_{stamp}.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["instruction", "response", "example_type", "provenance", "source_ref"]); w.writeheader(); w.writerows(rows)
    types = {}
    for r in rows: types[r["example_type"]] = types.get(r["example_type"], 0) + 1
    real = sum(1 for r in rows if r["provenance"].startswith("real_observation"))
    info = {"path": str(path), "rows": len(rows), "real_observation_rows": real, "generated_rows": len(rows) - real - sum(1 for r in rows if r["provenance"] in ("computed_from_dossier", "gbif_reference")),
            "by_type": types, "columns": ["instruction", "response", "example_type", "provenance", "source_ref"]}
    log(db, "dataset_prepared", "prepared", detail=info)
    return info


# ---------------------------------------------------------------- 2. upload / 3. adapt / evaluation / download
def upload_dataset(db: Session, path: str, name: str | None = None, processing_mode: str | None = None):
    c = _client()
    kw = {"name": name or Path(path).stem, "column_mapping": {"prompt": "instruction", "completion": "response"}}
    if processing_mode: kw["processing_mode"] = processing_mode
    res = call(c.datasets.upload_file, path, **kw)
    d = _dump(res)
    did = d.get("dataset_id") or d.get("id")
    with open(path, encoding="utf-8") as f: n = max(sum(1 for _ in f) - 1, 0)
    log(db, "dataset_uploaded", d.get("status", "uploaded"), dataset_id=did,
        detail={"response": d, "local_file": path, "uploaded_at": datetime.utcnow().isoformat(), "source": "SignalDNA prepared dataset", "local_row_count": n})
    return d


def dataset_status(db, dataset_id):
    c = _client()
    s = _dump(call(c.datasets.get_status, dataset_id)); full = _dump(call(c.datasets.get, dataset_id))
    log(db, "dataset_status", s.get("status", "?"), dataset_id=dataset_id, detail={"status": s})
    return {"status": s, "dataset": full}


def adapt_dataset(db, dataset_id, max_rows=None, estimate=False, augment=False):
    c = _client()
    kw = {"column_mapping": {"prompt": "instruction", "completion": "response"}}
    if max_rows: kw["job_specification"] = {"max_rows": int(max_rows)}
    if estimate: kw["estimate"] = True
    res = _dump(call(c.datasets.run, dataset_id, **kw))
    log(db, "adapt_estimate" if estimate else "adapt_launched", "estimate" if estimate else "launched", dataset_id=dataset_id, detail=res)
    out = {"adapt": res}
    if augment and not estimate:
        try:
            out["augment"] = _dump(call(c.datasets.augment, dataset_id, fill_to_recommended=True, training_type="instruction_dataset"))
            log(db, "augmentation_launched", "launched", dataset_id=dataset_id, detail=out["augment"])
        except AdaptionError as e:
            out["augment_error"] = str(e); log(db, "augmentation_launched", "error", dataset_id=dataset_id, error=str(e))
    return out


def evaluation(db, dataset_id):
    c = _client()
    ev = _dump(call(c.datasets.get_evaluation, dataset_id))
    ds = _dump(call(c.datasets.get, dataset_id))
    log(db, "evaluation", (ev or {}).get("status") or "retrieved", dataset_id=dataset_id, detail={"evaluation": ev, "summary": (ds or {}).get("evaluation_summary")})
    return {"evaluation": ev, "evaluation_summary": (ds or {}).get("evaluation_summary"), "dataset_status": (ds or {}).get("status")}


def download_dataset(db, dataset_id, fmt="csv"):
    c = _client()
    resp = call(c.datasets.download, dataset_id, file_format=fmt)
    dest = settings.upload_dir / "adaption" / f"adapted_{dataset_id}.{fmt}"
    if hasattr(resp, "write_to_file"): resp.write_to_file(str(dest))
    else: dest.write_bytes(resp.read() if hasattr(resp, "read") else bytes(resp))
    size = dest.stat().st_size
    log(db, "adapted_dataset_downloaded", "downloaded", dataset_id=dataset_id, detail={"path": str(dest), "bytes": size, "format": fmt})
    return {"path": str(dest), "bytes": size, "format": fmt}


# ---------------------------------------------------------------- 4. AutoScientist
def list_models(db):
    c = _client()
    res = _dump(call(c.autoscientist.list_models))
    return res


def start_training(db, dataset_id, model=None, training_method="instruction", max_iterations=None, target_win_rate=None, hyperparams=None):
    c = _client()
    kw = {"dataset_id": dataset_id, "training_method": training_method}
    if model: kw["model"] = model
    if max_iterations: kw["max_iterations"] = float(max_iterations)
    if target_win_rate: kw["target_win_rate"] = float(target_win_rate)
    if hyperparams: kw["hyperparams"] = hyperparams
    run = _dump(call(c.autoscientist.create, **kw))
    log(db, "training_started", run.get("status", "created"), dataset_id=dataset_id, experiment_id=run.get("id"), detail={"request": kw, "response": run})
    return run


def training_status(db, experiment_id):
    c = _client()
    run = _dump(call(c.autoscientist.get, experiment_id))
    log(db, "training_status", run.get("status", "?"), dataset_id=run.get("dataset_id"), experiment_id=experiment_id, detail=run, error=run.get("error"))
    return run


def download_checkpoint(db, experiment_id):
    c = _client()
    run = _dump(call(c.autoscientist.get, experiment_id))
    if run.get("status") != "succeeded" or not run.get("download_available"):
        raise AdaptionError(f"Checkpoint not available: run status is '{run.get('status')}', download_available={run.get('download_available')}.", 409, "not_ready")
    resp = call(c.autoscientist.download, experiment_id)
    dest = settings.model_dir / "adaption" / f"{experiment_id}.artifact"
    if hasattr(resp, "write_to_file"): resp.write_to_file(str(dest))
    else: dest.write_bytes(resp.read() if hasattr(resp, "read") else bytes(resp))
    with open(dest, "rb") as f: head = f.read(4)
    kind = "zip/safetensors-bundle" if head[:2] == b"PK" else "gzip/tar" if head[:2] == b"\x1f\x8b" else "binary"
    last = db.query(ModelRegistry).filter_by(kind="adaption_llm").order_by(ModelRegistry.version.desc()).first()
    reg = ModelRegistry(name=f"adaption-autoscientist-{experiment_id[:8]}", kind="adaption_llm", version=(last.version + 1) if last else 1,
                        parent_id=last.id if last else None, path=str(dest), status="imported", origin="adaption-autoscientist",
                        config={"experiment_id": experiment_id, "base_model": run.get("model"), "best_win_rate": run.get("best_win_rate"),
                                "best_hyperparams": run.get("best_hyperparams"), "artifact_format_guess": kind, "bytes": dest.stat().st_size,
                                "dataset_id": run.get("dataset_id")},
                        notes="Language model trained by Adaption AutoScientist. Used for evidence interpretation / report text only when a compatible "
                              "runtime is configured; it does NOT replace the audio/image classifiers or numerical novelty detection.")
    db.add(reg); db.commit()
    log(db, "checkpoint_downloaded", "downloaded", dataset_id=run.get("dataset_id"), experiment_id=experiment_id, detail={"path": str(dest), "bytes": dest.stat().st_size, "format": kind})
    log(db, "model_registered", "registered", dataset_id=run.get("dataset_id"), experiment_id=experiment_id, detail={"model_registry_id": reg.id})
    return {"model_registry_id": reg.id, "path": str(dest), "bytes": dest.stat().st_size, "format_guess": kind}


def list_datasets(db):
    c = _client()
    page = call(c.datasets.list, limit=50)
    items = [_dump(x) for x in getattr(page, "data", None) or getattr(page, "items", None) or list(page)]
    return items
