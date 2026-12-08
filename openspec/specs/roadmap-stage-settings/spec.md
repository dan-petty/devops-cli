# roadmap-stage-settings Specification

## Purpose

Ensure `RoadmapStageConfig` omits the deleted `step_tokens` field and that stale YAML entries for it are ignored cleanly.

## Requirements

### Requirement: The stage settings drop step_tokens
`RoadmapStageConfig` SHALL declare no `step_tokens` field, and `src/`, `tests/`, `k8s/`, and `docs/` SHALL hold no `step_tokens` reference.

#### Scenario: The model fields hold no step_tokens and legacy config loads
- **WHEN** `tests/roadmap/stage/test_roadmap_stage_settings.py` runs and `git grep -n step_tokens -- src tests k8s docs` runs
- **THEN** `step_tokens` is absent from `RoadmapStageConfig.model_fields`, a config listing `step_tokens` loads cleanly without the attribute, and `git grep` finds no match

### Requirement: Pending live ConfigMap verification after merge
After the next apply of `k8s/devops/configmap.yaml`, an operator SHALL confirm `kubectl get configmap devops-cli-config -n devops -o yaml` holds no `step_tokens` key.

#### Scenario: Live ConfigMap post-merge verification
- **WHEN** `k8s/devops/configmap.yaml` is applied after merge
- **THEN** the live `devops-cli-config` ConfigMap holds zero occurrences of `step_tokens`
