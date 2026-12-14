# Proposal: #5506

## Why
The alternatives check reads untrusted web pages that can contain prompt injections. Previously the main container of `roadmap-alternatives` held a GitHub installation token alongside the model key. Separating `prepare`, `agent`, and `publish` enforces ADR 0061 so the model container holds no GitHub credential and `publish` enforces strict typed safe-outputs caps.

## What Changes
- Add `src/devops_cli/roadmap/alternatives_phases.py` with `prepare_alternatives`, `agent_alternatives`, `publish_alternatives`, and `CappedAlternativesPublisher` (per-kind write caps, item-target check, declared-kind check, and `AlternativesReply` validation).
- Add `require_agent_no_github_credentials` in `src/devops_cli/roadmap/phases/guard.py` and allow `AlternativesTools(store=None)` in `src/devops_cli/roadmap/alternatives.py` so `agent` makes zero GitHub requests.
- Add `--phase` and `--work` options to `devops roadmap alternatives` (`src/devops_cli/commands/roadmap_jobs.py`).
- Update `k8s/devops/workflowtemplate-roadmap-alternatives.yaml` to run init containers `prepare` and `agent` and main container `publish` with strict secret and volume separation (`agent` reads only `DEVOPS_CLI_AI_API_KEY` from `devops-jobs-llm-key` and mounts no `state/`).
- Extend `ValidatingAdmissionPolicy` `roadmap-service-jobs` (`k8s/devops/roadmap-service/admissionpolicy.yaml`) to refuse any `roadmap-*` WorkflowTemplate whose `agent` container uses `envFrom` or reads any Secret key other than `DEVOPS_CLI_AI_API_KEY` from `devops-jobs-llm-key` (`api-key`).

## Capabilities
- `roadmap-alternatives/agent`

## Impact
- Alternatives agent containers hold zero GitHub credentials and cannot issue GitHub requests.
- Any `roadmap-*` WorkflowTemplate violating ADR 0061's agent credential boundary is rejected at Kubernetes admission time.

## Feasibility
- Verified `k8s/devops/roadmap-service/admissionpolicy.yaml` compiles cleanly via `kubectl apply --dry-run=server`.
- Verified `workflowtemplate-roadmap-alternatives.yaml` passes `argo-lint`, `kubeconform`, and `kube-linter`.

## Existing Tool Considered
Kubernetes (`https://github.com/kubernetes/kubernetes`, Apache-2.0, maintained) provides init-container phase ordering, shared `emptyDir` volumes, key-level `secretKeyRef`, and `ValidatingAdmissionPolicy`. The phase handlers, agent credential guard, and capped safe-outputs writer are built in `src/devops_cli/roadmap/` (estimate: 200,000-300,000 agent tokens, 0.5 day).
