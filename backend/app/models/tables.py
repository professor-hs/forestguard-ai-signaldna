"""SQLAlchemy tables (PostgreSQL-compatible: JSON columns, no SQLite-only features)."""
from datetime import datetime
from sqlalchemy import (Column, Integer, String, Float, Boolean, DateTime, Text, JSON, ForeignKey)
from app.database.db import Base


def now():
    return datetime.utcnow()


class Dataset(Base):
    __tablename__ = "datasets"
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    source = Column(String(300), default="user-upload")
    license = Column(String(120), default="unspecified")
    status = Column(String(30), default="created")  # created|preprocessing|ready|failed
    is_demo = Column(Boolean, default=False)
    report = Column(JSON, default=dict)             # preprocessing report
    created_at = Column(DateTime, default=now)


class DatasetFile(Base):
    __tablename__ = "dataset_files"
    id = Column(Integer, primary_key=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id"), index=True)
    observation_id = Column(Integer, ForeignKey("observations.id"), nullable=True)
    original_name = Column(String(300))
    stored_path = Column(String(500))
    kind = Column(String(20))                       # audio|image|metadata
    sha256 = Column(String(64), index=True)
    size_bytes = Column(Integer)
    is_duplicate = Column(Boolean, default=False)
    license = Column(String(120), default="unspecified")
    source = Column(String(300), default="user-upload")
    created_at = Column(DateTime, default=now)


class Observation(Base):
    __tablename__ = "observations"
    id = Column(Integer, primary_key=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id"), nullable=True, index=True)
    source = Column(String(120), default="user-upload")      # user-upload|inaturalist|xeno-canto|...
    source_id = Column(String(120), nullable=True)
    source_url = Column(String(500), nullable=True)
    license = Column(String(120), default="unspecified")
    attribution = Column(String(500), nullable=True)
    is_demo = Column(Boolean, default=False)
    group_id = Column(String(120), nullable=True)            # recording/observation group (leakage-safe splits)
    label = Column(String(200), nullable=True)                # verified species label (never invented)
    audio_path = Column(String(500), nullable=True)
    image_path = Column(String(500), nullable=True)
    lat = Column(Float, nullable=True)
    lon = Column(Float, nullable=True)
    observed_at = Column(DateTime, nullable=True)
    habitat = Column(String(200), nullable=True)
    status = Column(String(30), default="pending")            # pending|analyzed|failed|rejected
    category = Column(String(30), nullable=True)              # known|unfamiliar|noise|ambiguous|unclassified
    predicted_species = Column(String(200), nullable=True)
    confidence = Column(Float, nullable=True)
    novelty_score = Column(Float, nullable=True)
    noise_type = Column(String(40), nullable=True)
    modalities = Column(JSON, default=list)
    quality = Column(JSON, default=dict)
    analysis = Column(JSON, default=dict)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=now)


class EcologicalMetadata(Base):
    __tablename__ = "ecological_metadata"
    id = Column(Integer, primary_key=True)
    observation_id = Column(Integer, ForeignKey("observations.id"), index=True)
    weather = Column(JSON, default=dict)
    weather_source = Column(String(300), nullable=True)
    extra = Column(JSON, default=dict)
    created_at = Column(DateTime, default=now)


class Embedding(Base):
    __tablename__ = "embeddings"
    id = Column(Integer, primary_key=True)
    observation_id = Column(Integer, ForeignKey("observations.id"), index=True)
    modality = Column(String(20), index=True)                 # audio|image
    vector = Column(JSON)
    backbone = Column(String(80))
    config = Column(JSON, default=dict)                       # feature extraction configuration
    model_version = Column(String(60), default="handcrafted-v1")
    created_at = Column(DateTime, default=now)


class Species(Base):
    __tablename__ = "species"
    id = Column(Integer, primary_key=True)
    scientific_name = Column(String(250), unique=True, index=True)
    common_name = Column(String(250), nullable=True)
    gbif_key = Column(Integer, nullable=True)
    taxonomy = Column(JSON, default=dict)
    created_at = Column(DateTime, default=now)


class TaxonomicReference(Base):
    __tablename__ = "taxonomic_references"
    id = Column(Integer, primary_key=True)
    species_id = Column(Integer, ForeignKey("species.id"), index=True)
    source = Column(String(60))
    source_url = Column(String(500))
    payload = Column(JSON, default=dict)
    created_at = Column(DateTime, default=now)


class ModelRegistry(Base):
    __tablename__ = "model_registry"
    id = Column(Integer, primary_key=True)
    name = Column(String(150))
    kind = Column(String(40))        # audio_classifier|image_classifier|prototype_library|adaption_llm
    version = Column(Integer, default=1)
    parent_id = Column(Integer, nullable=True)
    path = Column(String(500), nullable=True)
    classes = Column(JSON, default=list)
    config = Column(JSON, default=dict)
    thresholds = Column(JSON, default=dict)
    status = Column(String(30), default="trained")  # trained|imported|pending
    origin = Column(String(80), default="local")    # local|adaption-autoscientist
    is_active = Column(Boolean, default=False)      # requires explicit human approval
    approved_by = Column(String(120), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    artifact_sha256 = Column(String(64), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=now)


class TrainingJob(Base):
    __tablename__ = "training_jobs"
    id = Column(Integer, primary_key=True)
    kind = Column(String(30))
    status = Column(String(20), default="queued")   # queued|running|completed|failed
    progress = Column(Float, default=0.0)
    message = Column(Text, nullable=True)
    config = Column(JSON, default=dict)
    result = Column(JSON, default=dict)
    model_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=now)
    finished_at = Column(DateTime, nullable=True)


class ModelMetric(Base):
    __tablename__ = "model_metrics"
    id = Column(Integer, primary_key=True)
    model_id = Column(Integer, ForeignKey("model_registry.id"), index=True)
    split = Column(String(20), default="test")
    metrics = Column(JSON, default=dict)
    confusion_matrix = Column(JSON, default=dict)
    created_at = Column(DateTime, default=now)


class UnknownCluster(Base):
    __tablename__ = "unknown_clusters"
    id = Column(Integer, primary_key=True)
    code = Column(String(30), unique=True, index=True)       # UNKNOWN-001
    status = Column(String(20), default="active")            # active|dissolved
    size = Column(Integer, default=0)
    stats = Column(JSON, default=dict)
    centroid_2d = Column(JSON, default=list)
    priority = Column(Float, default=0.0)
    investigation_status = Column(String(20), default="pending")
    created_at = Column(DateTime, default=now)
    updated_at = Column(DateTime, default=now)


class ClusterMember(Base):
    __tablename__ = "cluster_members"
    id = Column(Integer, primary_key=True)
    cluster_id = Column(Integer, ForeignKey("unknown_clusters.id"), index=True)
    observation_id = Column(Integer, ForeignKey("observations.id"), index=True)
    x = Column(Float, nullable=True)
    y = Column(Float, nullable=True)
    similarity_to_centroid = Column(Float, nullable=True)


class DiscoveryDossier(Base):
    __tablename__ = "discovery_dossiers"
    id = Column(Integer, primary_key=True)
    cluster_id = Column(Integer, ForeignKey("unknown_clusters.id"), unique=True, index=True)
    content = Column(JSON, default=dict)
    generated_at = Column(DateTime, default=now)


class ExternalApiCache(Base):
    __tablename__ = "external_api_cache"
    id = Column(Integer, primary_key=True)
    cache_key = Column(String(64), unique=True, index=True)
    source = Column(String(40))
    url = Column(String(1000))
    payload = Column(JSON)
    fetched_at = Column(DateTime, default=now)


class AdaptionActivity(Base):
    __tablename__ = "adaption_activity"
    id = Column(Integer, primary_key=True)
    stage = Column(String(40), index=True)   # dataset_prepared|dataset_uploaded|adapt_launched|evaluation|training_started|training_status|checkpoint_downloaded|model_registered
    status = Column(String(30))              # as returned by the API (or 'error')
    dataset_id = Column(String(80), nullable=True, index=True)
    experiment_id = Column(String(80), nullable=True, index=True)
    detail = Column(JSON, default=dict)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=now)


class InvestigationReport(Base):
    __tablename__ = "investigation_reports"
    id = Column(Integer, primary_key=True)
    title = Column(String(250))
    kind = Column(String(30), default="expedition")
    content = Column(JSON, default=dict)
    pdf_path = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=now)


class SensorNode(Base):
    __tablename__ = "sensor_nodes"
    id = Column(Integer, primary_key=True)
    node_id = Column(String(60), unique=True, index=True, nullable=False)
    name = Column(String(150), nullable=False)
    node_type = Column(String(40), default="camera_node")  # camera_node|lighting_service_node|acoustic_node
    hardware_class = Column(String(80), default="ESP32-CAM")
    lat = Column(Float, nullable=True)
    lon = Column(Float, nullable=True)
    gps_accuracy_m = Column(Float, nullable=True)
    spacing_m = Column(Float, default=100.0)
    hex_q = Column(Integer, default=0)
    hex_r = Column(Integer, default=0)
    battery_pct = Column(Float, default=100.0)
    solar_mv = Column(Float, default=5100.0)
    power_mode = Column(String(30), default="low_power")   # low_power|active|corroborating|offline|shutdown
    comm_status = Column(String(30), default="online")     # online|degraded|offline
    wake_rate_limit_per_hr = Column(Integer, default=12)
    wake_count_hr = Column(Integer, default=0)
    manual_override = Column(Boolean, default=False)
    is_simulated = Column(Boolean, default=False)
    sensors = Column(JSON, default=list)                   # ["pir","ultrasonic","sound_level","mic","camera","bme280","gps"]
    config = Column(JSON, default=dict)
    last_seen = Column(DateTime, default=now)
    created_at = Column(DateTime, default=now)


class NodeNeighbour(Base):
    __tablename__ = "node_neighbours"
    id = Column(Integer, primary_key=True)
    node_id = Column(String(60), ForeignKey("sensor_nodes.node_id"), index=True)
    neighbour_id = Column(String(60), ForeignKey("sensor_nodes.node_id"), index=True)
    distance_m = Column(Float, nullable=True)
    link_status = Column(String(30), default="ok")


class SensorEvent(Base):
    __tablename__ = "sensor_events"
    id = Column(Integer, primary_key=True)
    event_id = Column(String(64), unique=True, index=True, nullable=False)
    node_id = Column(String(60), ForeignKey("sensor_nodes.node_id"), index=True)
    trigger_type = Column(String(40), nullable=False)      # pir_motion|ultrasonic_proximity|acoustic_level|manual|corroboration_request
    sensor_readings = Column(JSON, default=dict)
    camera_woken = Column(Boolean, default=False)
    wake_policy_reason = Column(String(300), nullable=True)
    observation_id = Column(Integer, ForeignKey("observations.id"), nullable=True)
    parent_event_id = Column(String(64), nullable=True)
    upload_status = Column(String(30), default="synced")   # synced|queued_offline|retrying|failed
    retry_count = Column(Integer, default=0)
    is_simulated = Column(Boolean, default=False)
    created_at = Column(DateTime, default=now)


class WelfareAlert(Base):
    __tablename__ = "welfare_alerts"
    id = Column(Integer, primary_key=True)
    observation_id = Column(Integer, ForeignKey("observations.id"), nullable=True)
    node_id = Column(String(60), nullable=True)
    title = Column(String(200), nullable=False)
    concern_type = Column(String(60), default="unusual_vocalization")  # unusual_vocalization|activity_change|prolonged_immobility|possible_injury
    evidence = Column(JSON, default=dict)
    baseline_change = Column(Text, nullable=True)
    model_version = Column(String(80), default="rule-baseline-v1")
    uncertainty = Column(Text, nullable=False)
    location_quality = Column(String(120), nullable=True)
    review_status = Column(String(30), default="pending")  # pending|under_review|escalated_vet|dismissed
    reviewed_by = Column(String(120), nullable=True)
    review_notes = Column(Text, nullable=True)
    recommended_action = Column(Text, default="Inspect by authorised forest officers or wildlife veterinarians. Do not autonomously intervene.")
    is_simulated = Column(Boolean, default=False)
    created_at = Column(DateTime, default=now)


class HazardEvent(Base):
    __tablename__ = "hazard_events"
    id = Column(Integer, primary_key=True)
    node_id = Column(String(60), nullable=True)
    observation_id = Column(Integer, ForeignKey("observations.id"), nullable=True)
    hazard_type = Column(String(50), default="possible_fire")  # possible_fire|smoke|thermal_anomaly|temperature_spike|equipment_fault
    evidence = Column(JSON, default=dict)
    sensor_readings = Column(JSON, default=dict)
    uncertainty = Column(Text, default="Uncertified sensor-based indicator; requires immediate human verification.")
    review_status = Column(String(30), default="pending")      # pending|acknowledged|dispatched_human|resolved|false_alarm
    reviewed_by = Column(String(120), nullable=True)
    review_notes = Column(Text, nullable=True)
    is_simulated = Column(Boolean, default=False)
    created_at = Column(DateTime, default=now)


class DroneRequest(Base):
    __tablename__ = "drone_requests"
    id = Column(Integer, primary_key=True)
    alert_type = Column(String(40), nullable=True)         # welfare|hazard|discovery|manual
    alert_id = Column(Integer, nullable=True)
    node_id = Column(String(60), nullable=True)
    purpose = Column(Text, nullable=False)
    target_lat = Column(Float, nullable=True)
    target_lon = Column(Float, nullable=True)
    status = Column(String(30), default="proposed")        # proposed|awaiting_authorisation|approved|rejected|in_progress|completed
    operator_name = Column(String(120), nullable=True)
    permission_ref = Column(String(120), nullable=True)
    geofence_ok = Column(Boolean, default=False)
    weather_ok = Column(Boolean, default=False)
    human_approved_by = Column(String(120), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    rejection_reason = Column(Text, nullable=True)
    is_simulated = Column(Boolean, default=True)
    created_at = Column(DateTime, default=now)
    updated_at = Column(DateTime, default=now)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True)
    actor = Column(String(120), default="system")
    action = Column(String(80), nullable=False)
    target_type = Column(String(60), nullable=True)
    target_id = Column(String(80), nullable=True)
    details = Column(JSON, default=dict)
    created_at = Column(DateTime, default=now)


class ObservationReview(Base):
    """Stores field-scientist review decisions SEPARATELY from original model predictions."""
    __tablename__ = "observation_reviews"
    id = Column(Integer, primary_key=True)
    observation_id = Column(Integer, ForeignKey("observations.id"), index=True, nullable=False)
    reviewer = Column(String(120), nullable=False)
    decision = Column(String(40), nullable=False)   # accepted|rejected|unresolved|confirmed_unknown_candidate
    suggested_species = Column(String(200), nullable=True)
    notes = Column(Text, nullable=True)
    original_model_category = Column(String(40), nullable=True)
    original_model_species = Column(String(200), nullable=True)
    created_at = Column(DateTime, default=now)


# ------------------------------------------------------------------ Mission 02: The Ghost Population
class GhostRun(Base):
    __tablename__ = "ghost_runs"
    id = Column(Integer, primary_key=True)
    dataset_version = Column(String(80), nullable=False)
    model_version = Column(String(80), default="hierarchical-occ-v1")
    status = Column(String(30), default="ingested")   # ingested|trained|failed
    counts = Column(JSON, default=dict)
    data_quality_report = Column(JSON, default=dict)
    cal_blind_split = Column(JSON, default=dict)
    model_metrics = Column(JSON, default=dict)
    parameters = Column(JSON, default=dict)
    provenance = Column(JSON, default=dict)
    created_at = Column(DateTime, default=now)


class GhostSite(Base):
    __tablename__ = "ghost_sites"
    id = Column(Integer, primary_key=True)
    site_id = Column(String(60), unique=True, index=True, nullable=False)
    region = Column(String(40), index=True, nullable=False)
    elevation_m = Column(Float, nullable=True)
    initial_canopy = Column(Float, nullable=True)
    initial_isolation = Column(Float, nullable=True)
    audit_cost = Column(Float, nullable=False, default=1.0)
    split = Column(String(20), index=True, default="BLIND")  # CAL|BLIND
    lat = Column(Float, nullable=True)
    lon = Column(Float, nullable=True)


class GhostSpecies(Base):
    __tablename__ = "ghost_species"
    id = Column(Integer, primary_key=True)
    species_id = Column(String(60), unique=True, index=True, nullable=False)
    name = Column(String(200), nullable=True)
    guild = Column(String(80), nullable=True)
    audio_suitability = Column(Float, nullable=True)
    camera_suitability = Column(Float, nullable=True)
    conservation_weight = Column(Float, default=1.0)


class GhostHabitat(Base):
    __tablename__ = "ghost_habitat"
    id = Column(Integer, primary_key=True)
    site_id = Column(String(60), ForeignKey("ghost_sites.site_id"), index=True)
    wave = Column(String(20), index=True)
    canopy_fraction = Column(Float, nullable=True)
    fragmentation = Column(Float, nullable=True)
    disturbance_index = Column(Float, nullable=True)
    water_availability = Column(Float, nullable=True)


class GhostSurvey(Base):
    __tablename__ = "ghost_surveys"
    id = Column(Integer, primary_key=True)
    survey_id = Column(String(80), unique=True, index=True, nullable=False)
    site_id = Column(String(60), ForeignKey("ghost_sites.site_id"), index=True)
    wave = Column(String(20), index=True)
    replicate = Column(Integer, nullable=True)
    modality = Column(String(30), nullable=True)       # camera|audio
    scheduled_minutes = Column(Float, nullable=True)
    active_minutes = Column(Float, nullable=True)
    noise_index = Column(Float, nullable=True)
    obstruction_index = Column(Float, nullable=True)
    rain_index = Column(Float, nullable=True)
    firmware = Column(String(60), nullable=True)
    time_of_day = Column(String(40), nullable=True)


class GhostDetectorOutput(Base):
    __tablename__ = "ghost_detector_outputs"
    id = Column(Integer, primary_key=True)
    survey_id = Column(String(80), ForeignKey("ghost_surveys.survey_id"), index=True)
    species_id = Column(String(60), ForeignKey("ghost_species.species_id"), index=True)
    reported_detection = Column(Integer, nullable=True)  # 0|1|None
    model_score = Column(Float, nullable=True)
    event_count = Column(Integer, nullable=True)
    is_valid = Column(Boolean, default=True)


class GhostReferenceOccupancy(Base):
    __tablename__ = "ghost_reference_occupancy"
    id = Column(Integer, primary_key=True)
    site_id = Column(String(60), ForeignKey("ghost_sites.site_id"), index=True)
    species_id = Column(String(60), ForeignKey("ghost_species.species_id"), index=True)
    wave = Column(String(20), index=True)
    occupied = Column(Integer, nullable=False)  # 0|1 (CAL sites ONLY)


class GhostPrediction(Base):
    __tablename__ = "ghost_predictions"
    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, ForeignKey("ghost_runs.id"), index=True)
    site_id = Column(String(60), index=True)
    species_id = Column(String(60), index=True)
    wave = Column(String(20), index=True)
    split = Column(String(20), index=True)  # CAL|BLIND
    raw_detection_rate = Column(Float, nullable=True)
    estimated_occupancy = Column(Float, nullable=False)
    detection_prob = Column(Float, nullable=True)
    ci_low = Column(Float, nullable=True)
    ci_high = Column(Float, nullable=True)
    uncertainty = Column(Float, nullable=False)
    confidence_category = Column(String(40), nullable=False)
    effective_effort = Column(Float, default=0.0)
    observation_coverage = Column(Float, default=0.0)
    n_surveys = Column(Integer, default=0)
    trend_category = Column(String(80), nullable=True)
    explanation = Column(Text, nullable=True)
    warnings = Column(JSON, default=list)
    priority_score = Column(Float, default=0.0)


class GhostVerificationPlan(Base):
    __tablename__ = "ghost_verification_plans"
    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, ForeignKey("ghost_runs.id"), index=True)
    budget_limit = Column(Float, default=30.0)
    min_per_region = Column(Integer, default=2)
    total_cost = Column(Float, default=0.0)
    remaining_budget = Column(Float, default=30.0)
    feasible = Column(Boolean, default=True)
    message = Column(Text, nullable=True)
    selected_sites = Column(JSON, default=list)
    manual_overrides = Column(JSON, default=dict)
    created_at = Column(DateTime, default=now)
