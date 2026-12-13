# Proposal: #9742

## Why
#9742: an audit of merged Service pull requests found 3 statements on `main` that are false.
1. The help of `devops k8s probe --timeout` says the count includes the start of the pod. In `probe_http_from_pod`, `_start_pod` waits up to `DEFAULT_PROBE_POD_START_SECONDS` (120 s) first. Only after that does `_measure_http` start its deadline. A start of 120 s and a timeout of 60 s can take 180 s.
2. The spec `ci-fail-to-pass` says a fix that changes a case under `tests/fixtures/prometheus_rules/` and a line under `src/` passes the job. A YAML case is a support file (`is_support_file`), so the report has no outcome and the check fails.
3. The spec `k8s-environment-root` says `orderFirst` holds 3 kinds. `k8s/devops/kustomization.yaml` holds 18, because a custom `orderFirst` replaces the Kustomize defaults. The scenario checks only some kinds, so a block of 3 kinds would pass it.

## What Changes
- Reword `HELP.k8s.probe_timeout` and regenerate `docs/commands/k8s.md`.
- Change the scenario of `ci-fail-to-pass` to a changed `test_*.py` module under `tests/prometheus/`, and say that a YAML case is no proof alone.
- Replace the sentence of 3 kinds in `k8s-environment-root` with the real rule, and add the order of ServiceAccount, ConfigMap, PersistentVolumeClaim and Service before Deployment to the scenario.

## Capabilities
- `ci-fail-to-pass`: modified requirement "The job that runs the check holds promtool on PATH".
- `k8s-environment-root`: modified requirement "The kustomization orders the base for the two order rules".

## Impact
Text only. No code changes. The help text of one option and the generated command page change.

## Feasibility
Each statement was checked again on `origin/main`. `uv run devops kustomize build k8s/devops` puts each ServiceAccount, ConfigMap, PersistentVolumeClaim, Service, PriorityClass and NetworkPolicy before each Deployment.

## Existing Tool Considered
None needed. The change edits text only.
