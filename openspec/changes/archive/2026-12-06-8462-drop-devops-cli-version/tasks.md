# Tasks

## 1. Behavior

- [x] 1.1 Write failing test proving `deploy-stack --stack infra --dry-run` fails when the version template is missing from the environment tree.
  - Verification: `$ uv run pytest -n 0 tests/commands/k8s/test_k8s.py -k test_deploy_stack_infra_dry_run_succeeds`
- [x] 1.2 Remove `Path("argo-workflows", "workflowtemplate-version.yaml")` from `POST_HELM_BY_STACK["infra"]` and update `tests/commands/k8s/test_k8s.py`.
  - Verification: `$ uv run pytest -n 0 tests/commands/k8s/test_k8s.py`

## 2. Documents

- [x] 2.1 Add dated `Status History` lines to ADR 0008 and ADR 0040 and verify ADR invariants.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_records.py`
- [x] 2.2 Confirm zero `workflowtemplate-version` matches in `src` and `tests/commands` and run `make lint`.
  - Verification: `$ make lint`
