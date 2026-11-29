# Tasks

## 1. Behavior

- [x] 1.1 Add `DEVOPS_CLI_CONFIG_OVERRIDE` settings layer, precedence, cache stamps, `audit-keys`, and `env.py` registration
  - Verification: `$ uv run pytest -q tests/config/ tests/telemetry/test_config_env_overrides.py tests/security/test_config_declarations.py`
- [x] 1.2 Check in parameterized `k8s/devops/configmap.yaml`, `configmap-sandbox.yaml`, and `configmap-overrides.yaml`; update pod `projected` volumes, admission policy, `stack_lifecycle.py`, and k8s gate/CLI tests
  - Verification: `$ uv run pytest -q tests/k8s/ tests/commands/k8s/ tests/gate/`

## 2. Documents

- [x] 2.1 Update docs, regenerate CLI/env docs, and pass CI gates (`k8s`, `kube-linter`, `docs`, `lint`, `format`, `openspec`, `mypy`)
  - Verification: `$ uv run devops docs generate && uv run devops ci --check --only k8s,kube-linter,docs,lint,format,actionlint,zizmor,domain,openspec`
