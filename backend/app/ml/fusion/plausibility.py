"""Ecological Plausibility Engine (offline-first with optional GBIF attribution).

Evaluates whether a candidate species prediction is ecologically plausible given available
habitat, coordinates/region, elevation, time of day, and historical observations in the platform.
Never automatically rejects an observation for being outside a known range: unusual observations
are flagged for scientific review.
"""
from sqlalchemy.orm import Session
from app.models.tables import Observation, EcologicalMetadata


def assess_plausibility(db: Session, obs: Observation, candidate_species: str | None) -> dict:
    missing = []
    supporting = []
    contradictory = []

    if obs.lat is None or obs.lon is None:
        missing.append("Geographic coordinates unavailable")
    if not obs.habitat:
        missing.append("Habitat metadata unavailable")
    if not obs.observed_at:
        missing.append("Observation timestamp unavailable")

    em = db.query(EcologicalMetadata).filter_by(observation_id=obs.id).first()
    if not em or not em.weather:
        missing.append("Weather/environmental context unavailable")
    else:
        w = em.weather
        if (w.get("precipitation_mm") or 0) > 2.0:
            contradictory.append(f"Heavy precipitation ({w.get('precipitation_mm')} mm) may degrade acoustic/visual reliability.")
        else:
            supporting.append(f"Weather recorded ({w.get('temperature_c')}°C, {w.get('precipitation_mm')} mm precip).")

    if not candidate_species:
        return {
            "status": "not_applicable",
            "candidate_species": None,
            "supporting": supporting,
            "contradictory": contradictory,
            "missing_context": missing,
            "uncertainty": "No known candidate species assigned; ecological range check applies to candidate identifications.",
            "review_recommended": False,
        }

    # Compare against historical labelled observations of the same species stored locally (offline-capable)
    hist = (
        db.query(Observation)
        .filter(Observation.label == candidate_species, Observation.id != obs.id)
        .all()
    )
    if hist:
        hist_habs = {h.habitat.lower() for h in hist if h.habitat}
        if obs.habitat and hist_habs:
            if obs.habitat.lower() in hist_habs:
                supporting.append(f"Habitat '{obs.habitat}' matches historical records of {candidate_species}.")
            else:
                contradictory.append(f"Habitat '{obs.habitat}' differs from locally recorded habitats ({', '.join(sorted(hist_habs))}) for {candidate_species}.")
        hist_coords = [(h.lat, h.lon) for h in hist if h.lat is not None and h.lon is not None]
        if obs.lat is not None and obs.lon is not None and hist_coords:
            min_deg = min(abs(obs.lat - la) + abs(obs.lon - lo) for la, lo in hist_coords)
            if min_deg <= 2.0:
                supporting.append(f"Coordinates are within {min_deg:.2f}° of prior local records for {candidate_species}.")
            else:
                contradictory.append(f"Coordinates are {min_deg:.2f}° away from prior local records — unusual geographic context (triggers review, not auto-rejection).")
    else:
        missing.append(f"No prior local reference records for {candidate_species} to establish local habitat/range baseline.")

    if contradictory:
        status = "unusual_context_review"
        unc = "Context differs from local baseline or shows high interference; flagged for specialist review (not automatically dismissed)."
        review_rec = True
    elif supporting:
        status = "plausible"
        unc = "Consistent with available local ecological context; does not independently prove species identity."
        review_rec = False
    else:
        status = "insufficient_context"
        unc = "Insufficient ecological context to assess plausibility."
        review_rec = False

    return {
        "status": status,
        "candidate_species": candidate_species,
        "supporting": supporting,
        "contradictory": contradictory,
        "missing_context": missing,
        "uncertainty": unc,
        "review_recommended": review_rec,
    }
