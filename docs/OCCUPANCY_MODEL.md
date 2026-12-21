# Hierarchical Occupancy-Detection Model Specification

## Mathematical Formulation
For site `i`, species `s`, wave `w`, and repeat survey `j`:

- **Occupancy prior:** $\psi(i, s, w) = P(z_{i,s,w} = 1 \mid X^{\text{occ}}_{i,s,w})$ fitted via regularised logistic regression on CAL ground truth using site covariates (`region`, `elevation_m`, `initial_canopy`, `initial_isolation`), wave habitat covariates (`canopy_fraction`, `fragmentation`, `disturbance_index`, `water_availability`), species covariates (`guild`, `conservation_weight`), and `wave`.
- **Conditional detection probability:** $p(i, s, j) = P(y_{i,s,j} = 1 \mid z_{i,s,w} = 1, X^{\text{det}}_{i,s,j})$ fitted strictly on CAL surveys where `occupied == 1` and `active_minutes > 0`, using `log1p(active_minutes)`, `active_minutes / scheduled_minutes`, `modality`, `audio_suitability`, `camera_suitability`, `noise_index`, `obstruction_index`, `rain_index`, `firmware`, and `time_of_day`.
- **Empirical false-positive rate:** $fp$ estimated via Laplace-smoothed empirical detection rate on CAL surveys where `occupied == 0`.
- **Zero-effort rule:** Whenever `active_minutes <= 0` or the detector output is missing/invalid, the survey contributes likelihood ratio `1` (zero evidence of absence).
- **Bayesian posterior occupancy:**
  $$P(z_{i,s,w}=1 \mid y_{1..J}) = \frac{\psi L_1}{\psi L_1 + (1-\psi) L_0}$$
  where $L_1 = \prod_j p_j^{y_j}(1-p_j)^{1-y_j}$ and $L_0 = \prod_j fp^{y_j}(1-fp)^{1-y_j}$.

## Validation & Uncertainty
- Validated via **site-grouped K-fold cross-validation** (`GroupKFold` by `site_id`) strictly on CAL sites (zero site-level leakage, zero BLIND usage).
- Reports Brier score, Log loss, ROC-AUC, Precision, Recall, 5-bin calibration table, and direct comparison against a raw-detection baseline.
- Uncertainty combines cross-validation fold ensemble spread (epistemic) with effort-adjusted posterior binomial variance (aleatoric), yielding 90% intervals and 4 confidence categories (`High confidence`, `Moderate confidence`, `Low confidence`, `Insufficient evidence`).
