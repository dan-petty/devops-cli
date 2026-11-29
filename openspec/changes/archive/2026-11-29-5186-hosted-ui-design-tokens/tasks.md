# Tasks

## 1. Behavior

- [x] 1.1 Add failing design tests in `tests/design/test_hosted.py`, `tests/design/test_contrast.py`, `tests/design/test_tokens.py`, and `tests/design/test_design_spec.py` for `hosted_css()`, Style Dictionary hosted outputs, hosted contrast pairs, and the nine-UI `docs/DESIGN.md` inventory
  - Verification: `$ uv run pytest tests/design -n 0 --timeout 60`
- [x] 1.2 Add Style Dictionary configs in `design/sd/hosted/`, token-only maps in `src/devops_cli/design/css/hosted/`, `Makefile` build targets in `design-tokens`, and `src/devops_cli/design/hosted.py` re-exported from `devops_cli.design`; run `make design-tokens` to generate `src/devops_cli/design/hosted/*.css`
  - Verification: `$ uv run pytest tests/design -n 0 --timeout 60`

## 2. Documents

- [x] 2.1 Add the `"Hosted service UIs"` target row and nine-UI upstream inventory table (plus `design/sd/hosted/` build notes) to `docs/DESIGN.md`
  - Verification: `$ uv run devops ci --check --only docs,openspec,lint,format,typecheck,constructs`

## Workflow follow-up

- `dan-petty/homelab#294`: consumes the generated `src/devops_cli/design/hosted/` stylesheets (`argocd.css`, `gitea.css`, `gitea-light.css`, `gitea-dark.css`) and applies supported `system`/`auto` theme defaults in cluster manifests (`k8s/argocd/values.yaml`, `k8s/gitea/values.yaml`, `k8s/llm/`, `k8s/mattermost/`, `k8s/monitoring/grafana-values.yaml`).
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
