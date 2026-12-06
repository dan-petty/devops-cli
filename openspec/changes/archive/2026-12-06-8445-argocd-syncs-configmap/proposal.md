# Proposal: #8445

## Why

Since #7827, git holds ConfigMap `devops-cli-config` as `k8s/devops/configmap.yaml`, and Argo CD syncs it. `k8s/README.md`, `docs/CLUSTER.md`, and seven OpenSpec spec files still state that git does not hold the ConfigMap, that `deploy-stack` creates it everywhere, that a live `kubectl patch` edits it, or that `k8s/devops/configmap.example.yaml` exists.

## What Changes

- Update `k8s/README.md` (`Accepted exceptions` and live-value rules) to document git ownership of `k8s/devops/configmap.yaml`, Argo CD sync and self-heal, `devops-cli-config-overrides` in `dan-petty/homelab`, and the native-cluster `deploy-stack` path.
- Update `docs/CLUSTER.md` to match the Argo CD ownership and sync model and remove the stale `kubectl patch configmap devops-cli-config` instruction.
- Update the remaining `k8s/devops/configmap.example.yaml` references outside `openspec/specs/roadmap-stage/` across seven OpenSpec specs to `k8s/devops/configmap.yaml`.

## Capabilities

### Modified Capabilities

- `ai-spend-pricing`: Rename `k8s/devops/configmap.example.yaml` references to `k8s/devops/configmap.yaml`.
- `decision-workflows`: Rename `k8s/devops/configmap.example.yaml` reference to `k8s/devops/configmap.yaml`.
- `infra-drift`: Rename `k8s/devops/configmap.example.yaml` reference to `k8s/devops/configmap.yaml`.
- `project-brain/index`: Rename `k8s/devops/configmap.example.yaml` reference to `k8s/devops/configmap.yaml`.
- `roadmap-fix-checks`: Rename `k8s/devops/configmap.example.yaml` reference to `k8s/devops/configmap.yaml`.
- `roadmap-implement-job/selection`: Rename `k8s/devops/configmap.example.yaml` reference to `k8s/devops/configmap.yaml`.
- `roadmap-service-deployment`: Rename `k8s/devops/configmap.example.yaml` references to `k8s/devops/configmap.yaml`.

## Impact

- Affected docs: `k8s/README.md`, `docs/CLUSTER.md`.
- Affected specs: `openspec/specs/{ai-spend-pricing,decision-workflows,infra-drift,project-brain/index,roadmap-fix-checks,roadmap-implement-job/selection,roadmap-service-deployment}/spec.md`.

## Feasibility

Confirmed in `k8s/devops/kustomization.yaml`, `k8s/devops/configmap.yaml`, `src/devops_cli/commands/k8s/stack_lifecycle.py`, `k8s/README.md`, `docs/CLUSTER.md`, and `openspec/specs/`. `k8s/devops/configmap.example.yaml` is absent on `origin/main`, while 15 references in 7 non-`roadmap-stage` spec files and the stale prose in `k8s/README.md` and `docs/CLUSTER.md` remain.

## Existing Tool Considered

The alternatives check recorded `not-applicable` with `Tool: none found`. Documentation and spec edits cannot be replaced by an external library. Build cost: ~1,500 tokens and ~10 minutes.
