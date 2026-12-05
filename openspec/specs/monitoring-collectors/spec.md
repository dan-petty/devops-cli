# monitoring-collectors Specification

## Purpose

Keeps the stream labels of the monitoring collectors for the roadmap Service pods: the router pod keeps one stream set, so its one pod serves every repository without a per-repository stream label.

## Requirements

### Requirement: The router pod keeps its stream labels
The router Deployment `roadmap-service` MUST carry no `roadmap.devops-cli/repository` annotation on its pod template, so the router pod gets no `repo` stream label and its one pod keeps one stream set. The mapping of that annotation to the Loki stream label `repo` for a unit pod is outside this repository: it is the follow-up `dan-petty/homelab#270`.

#### Scenario: The rendered router Deployment carries no repository annotation
- **WHEN** I run `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` over the manifests of `k8s/devops/roadmap-service/`
- **THEN** the check passes, and the rendered Deployment `roadmap-service` in namespace `devops` carries no `roadmap.devops-cli/repository` annotation on its pod template
