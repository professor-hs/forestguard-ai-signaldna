# Data and Model Card — ForestGuard AI (SignalDNA)

## Intended Use
Conservation monitoring, acoustic/visual evidence organisation, open-set anomaly triage, and human-in-the-loop scientific review.

## Out-of-Scope & Prohibited Claims
- **Not** a confirmed new-species discovery engine (requires qualified taxonomic and often genetic review).
- **Not** a veterinary diagnostic tool (welfare alerts are unconfirmed concerns only).
- **Not** a certified fire detection or autonomous suppression system.
- **Not** an autonomous drone launcher or predator-deterrence playback system.
- Does **not** infer individual identity, age, sex, weight, mating, or pregnancy from partial images or routine audio.

## Models & Features
| Component | Implementation | Limitations |
| --- | --- | --- |
| Acoustic Features | `librosa` MFCC (20) + delta, 16 log-Mel bands, spectral stats, YIN pitch, onset/rhythm | Handcrafted baseline; not a regional pretrained bioacoustic foundation model. |
| Visual Features | Handcrafted HSV/Sobel/LBP/spatial descriptor or optional `torchvision` ResNet-18 (`IMAGE_BACKBONE=resnet18`) | ImageNet features are general-purpose, not validated local forest detectors. |
| Noise Classifier | Rule-based spectral heuristics (`wind`, `rain`, `water`, `insects`, `human_activity`, `machinery`, `biological`, `unresolved`) | Heuristic baseline; returns evidence scores for auditability. |
| Supervised Classifiers | `scikit-learn` MLP (128-64) or Logistic Regression on stored embeddings with group-aware splits | Flags warnings whenever `<60` labelled samples exist; requires human approval to activate. |
| Open-Set Detector | Prototype cosine similarity + leave-one-out Youden's J calibration | Marked `uncalibrated` when labelled reference counts are insufficient. |
| Adaption AI Models | Official `adaption` SDK (Adaptive Data + AutoScientist) | Language models used for evidence interpretation/report text only — never replace audio/image classifiers or novelty math. |

## Data Provenance & Licensing
- Originals are never overwritten; derived spectrograms and features are stored separately with extraction config and version metadata.
- Demo records loaded via **RUN DISCOVERY EXPEDITION** come from real licensed iNaturalist observations and are tagged `is_demo=true` (`DEMO DATA`).
- Sensitive species coordinates can be masked (`MASK_SENSITIVE_COORDS=true` or `?mask_coords=true` on the map/dashboard).
