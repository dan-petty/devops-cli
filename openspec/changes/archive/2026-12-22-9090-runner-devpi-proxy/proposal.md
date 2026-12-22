# Proposal: #9090

## Why
The runner CronJob `devops-cli-runner` fetched Python packages from the public package index instead of the in-cluster `devpi` pull-through cache deployed by `dan-petty/homelab#1063`.

## What Changes
- Set `DEVOPS_CLI_ROADMAP_IMPLEMENT_PYTHON_INDEX_URL` to `http://devpi.devpi.svc.cluster.local:3141/root/pypi/+simple/` on the `agent` container of `k8s/devops/cronjob-runner.yaml`.
- Derive `UV_INSECURE_HOST` from `roadmap.implement.python_index_url` in `environment()` (`src/devops_cli/roadmap/phases/agent.py`) when the scheme is `http`.
- Add `k8s/devops/networkpolicy-runner-devpi.yaml` (registered in `k8s/devops/kustomization.yaml`) admitting egress TCP `3141` to namespace `devpi` for `devops-cli-runner` and `roadmap-implement` pods.
- Add unit test coverage for `UV_INSECURE_HOST` in `tests/roadmap/phases/test_roadmap_phase_agent.py`.

## Capabilities
- `runner-devpi-proxy`: Routes runner Python package installs through the in-cluster `devpi` proxy.

## Impact
Runner Jobs pull packages through the cluster cache instead of the public internet.

## Feasibility
`dan-petty/homelab#1063` is closed. Live service `devpi/devpi` (`3141/TCP`) and `devpi-default-perimeter-ingress` (admitting `devops-cli-runner` and `roadmap-implement`) are active in the homelab cluster.

## Existing Tool Considered
Uses `uv`'s built-in `UV_INDEX_URL` and `UV_INSECURE_HOST` environment variables with the existing `devpi` service.
