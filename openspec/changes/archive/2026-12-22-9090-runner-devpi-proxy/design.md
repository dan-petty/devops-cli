# Design

## Decisions
- Set `DEVOPS_CLI_ROADMAP_IMPLEMENT_PYTHON_INDEX_URL` in `cronjob-runner.yaml` rather than changing the global default of `roadmap.implement.python_index_url`, keeping local/non-cluster runs on PyPI.
- Derive `UV_INSECURE_HOST` from `urlsplit(python_index_url).hostname` only when `scheme == "http"` so one setting remains the source of truth.
- Add explicit positive-selector NetworkPolicies (`devops-cli-runner-devpi-egress` and `roadmap-implement-devpi-egress`) matching the live `devpi-default-perimeter-ingress` policy.

## Rejected alternatives
- Change the default in `settings.py`: breaks non-cluster users and existing test assertions when unset.
- Hard-code `UV_INSECURE_HOST`: duplicates the hostname outside the URL setting.
- Allow `10.0.0.0/8` egress: violates least-privilege pod egress rules.
