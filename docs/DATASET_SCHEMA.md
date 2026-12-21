# Mission 02 Dataset Schema & Cleaning Rules

Expected supplementary CSV files (uploaded as a ZIP or 6 individual CSVs):

| File | Key Columns | Cleaning & Normalisation |
| --- | --- | --- |
| `sites.csv` | `site_id`, `region`, `elevation_m`, `initial_canopy`, `initial_isolation`, `audit_cost` | Uppercase trimmed `site_id` (`site-019` → `SITE-019`), uppercase `region`, deduplicated by `site_id`, numeric bounds checked. |
| `species.csv` | `species_id`, `guild`, `audio_suitability`, `camera_suitability`, `conservation_weight` | Uppercase `species_id`, lowercase `guild`, suitabilities bounded `[0, 1]`. |
| `habitat_by_wave.csv` | `site_id`, `wave`, `canopy_fraction`, `fragmentation`, `disturbance_index`, `water_availability` | Normalised `wave` (` W2 ` → `W2`), FK checked against `sites.csv`, fractions bounded `[0, 1]`. |
| `surveys.csv` | `survey_id`, `site_id`, `wave`, `replicate`, `modality`, `scheduled_minutes`, `active_minutes`, `noise_index`, `obstruction_index`, `rain_index`, `firmware`, `time_of_day` | Lowercase `modality` (` camera ` → `camera`), `active_minutes > scheduled_minutes` flagged and capped, zero-active surveys counted and preserved. |
| `detector_outputs.csv` | `survey_id`, `species_id`, `reported_detection`, `model_score`, `event_count` | FK checked, NA tokens (`NA`, `null`, empty) preserved as null, `model_score` outside `[0, 1]` flagged `is_valid=False` without silent deletion. |
| `reference_occupancy.csv` | `site_id`, `species_id`, `wave`, `occupied` | Determines CAL sites unless an explicit `split` column or override is provided. BLIND sites are never stored in `ghost_reference_occupancy`. |
