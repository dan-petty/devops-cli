# Tasks

## 1. Give a reviewed draft 4 fix rounds

Kind: config.

- [x] 1.1 Set `roadmap.review.rounds` to 5 in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`, and give the measured pass rates in the comment above it.
  Verification: `$ uv run devops kustomize build k8s/devops` (the ConfigMap of the Service holds `rounds: 5`)

## Workflow follow-up

- Pending an agent: 14 days after the release with this change, count the pull requests of the Service that got a fourth and a fifth review and how many of them passed, and post the result on #12342.
