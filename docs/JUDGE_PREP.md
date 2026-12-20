# Judge Prep & Anticipated Technical Questions

**Q: Does your system claim to discover new species automatically?**
No. Every unknown cluster (`UNKNOWN-001`, etc.) is explicitly labelled as an *unconfirmed pattern candidate* ranked by a transparent priority formula (`novelty`, `recurrence`, `reliability`) for specialist taxonomic review.

**Q: How do you prevent data leakage when training classifiers?**
All splits in `backend/app/ml/training/train.py` use `group_split()` by original recording/observation group (`group_id`), so segments from the same recording never appear in both training and test splits.

**Q: How do you handle missing modalities (e.g., audio without image) or disagreements?**
Our late-fusion open-set engine (`backend/app/ml/open_set/novelty.py`) scores only available modalities, never treats a missing modality as negative evidence, and flags cross-modality species disagreements as `ambiguous`.

**Q: Why don't you automatically launch drones or play predator sounds to deter animals?**
Playing predator sounds can cause severe stress, aggression, or ecological harm, and audio cannot reliably infer what an animal fears. Drone flights require licensed operators, aviation permissions, geofencing, weather checks, and explicit human approval. Both guardrails are enforced in backend code and audit-logged.

**Q: Is Adaption AI genuinely integrated or mocked?**
It is genuinely integrated using the official `adaption==0.21.0` Python SDK (`client.datasets.*` and `client.autoscientist.*`) across 12 backend endpoints with zero simulated API successes. When `ADAPTION_API_KEY` is absent, the UI honestly displays `CONNECT ADAPTION ACCOUNT`.
