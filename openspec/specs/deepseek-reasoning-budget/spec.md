# deepseek-reasoning-budget Specification

## Purpose

Ensure every DeepSeek task in the committed Kubernetes ConfigMaps sets a reasoning effort budget so reasoning cannot consume the entire output token limit.

## Requirements

### Requirement: DeepSeek tasks set a reasoning effort budget
Every task in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` whose `model` names a DeepSeek model SHALL set a non-empty `reasoning_effort`.

#### Scenario: Committed ConfigMaps set reasoning_effort on DeepSeek tasks
- **WHEN** `tests/k8s/test_k8s_configmap.py` loads `configmap.yaml` and `configmap-sandbox.yaml`
- **THEN** all seven DeepSeek tasks (`stage`, `refine`, `refine_review`, `consolidate`, `implement`, `fix_checks`, `chat`) specify `reasoning_effort: medium`

### Requirement: Structured DeepSeek replies have an output cap
The tasks `refine`, `refine_review` and `consolidate` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`, and the defaults of the tasks `review` and `review_defects`, SHALL set `max_tokens` to `DEFAULT_AI_REVIEW_MAX_TOKENS`, which is 64,000. The model does not always obey `reasoning_effort`, so the cap SHALL stop a reply that has no end.

#### Scenario: The committed ConfigMaps cap the structured tasks
- **WHEN** `tests/k8s/test_k8s_configmap.py` loads `configmap.yaml` and `configmap-sandbox.yaml`
- **THEN** `refine`, `refine_review` and `consolidate` set the same `max_tokens` as the default of the review task
