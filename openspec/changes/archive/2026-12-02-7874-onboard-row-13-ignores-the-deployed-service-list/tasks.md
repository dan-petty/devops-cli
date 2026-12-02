# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for row 13 reading rendered `devops-cli-config-overrides` (local-only pending/person, missing-tree person with `infra.repos`/`--k8s-dir`, both-present, and `docs/repos/onboard.md` reference)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run --no-sync pytest tests/github/onboard/test_onboard_rows.py tests/commands/test_repos_onboard.py -q`
- [x] 1.2 Add `--k8s-dir` to `devops repos onboard` / `OnboardOptions` and implement Kustomize-rendered `devops-cli-config-overrides` checking in `service_row`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run --no-sync devops ci test tests/github/onboard/test_onboard_rows.py tests/commands/test_repos_onboard.py`

## 2. Documents

- [x] 2.1 Update `docs/repos/onboard.md` for row 13 reading `devops-cli-config-overrides` from the rendered environment tree and regenerate CLI docs
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run --no-sync devops docs check && UV_COMPILE_BYTECODE=0 uv run --no-sync devops ci docs`
