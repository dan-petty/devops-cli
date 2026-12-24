## ADDED Requirements

### Requirement: The refine, consolidate and review tasks cap a reply
The tasks `refine`, `refine_review`, `consolidate`, `review` and `review_defects` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` SHALL set `max_tokens` to 64000. The model does not always obey `reasoning_effort`, so the cap SHALL stop a reply that has no end.

#### Scenario: The committed ConfigMaps cap the tasks
- **WHEN** `tests/k8s/test_k8s_configmap.py` loads `configmap.yaml` and `configmap-sandbox.yaml`
- **THEN** these five tasks set `max_tokens: 64000`, and no other task sets `max_tokens`
