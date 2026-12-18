# Tasks

## 1. Exclude blocking keys from removed keys

Kind: behavior. Reads: `src/devops_cli/k8s/secret_push.py`, `tests/k8s/test_cluster_secret_plan.py`. Changes: `src/devops_cli/k8s/secret_push.py`, `tests/k8s/test_cluster_secret_plan.py`.

- [x] 1.1 Write the failing tests first in `tests/k8s/test_cluster_secret_plan.py`, using the existing `_db_row`, `_install`, `plan_push` and `secret_line` helpers. Add a test that a live Secret owning `users.acl` with a plan entry in state `differs` (use a derived `DSN` whose live value differs, or build the plan with `plan_push`) has `users.acl` in no `removed_keys()` tuple and `secret_line(..., preview=True)` contains no `users.acl (no row) would remove`. Cover `missing` and `invalid` entries the same way. Add a test that a live Secret owning a key with no table row (`legacy`) still has it in `removed_keys()` and in the preview line as `legacy (no row) would remove`. On the base, the blocking-state tests fail because `removed_keys()` lists the key.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_plan.py` (fails before 1.2, passes after)
- [x] 1.2 In `SecretPlan.removed_keys()` of `src/devops_cli/k8s/secret_push.py`, exclude the keys of entries whose state is in `BLOCKING_STATES` before subtracting `data().keys()` and `live.foreign_keys` from `live.owned_keys`. Do not change `data()`, `secret_line()`, `changed()` or the apply manifest.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_plan.py tests/k8s/test_cluster_secret_push.py`
  - Verification: `$ uv run ruff check src/devops_cli/k8s/secret_push.py tests/k8s/test_cluster_secret_plan.py`
  - Verification: `$ uv run mypy src/devops_cli/k8s/secret_push.py`

## 2. Integration checks

Kind: other. Reads: `openspec/changes/10383-push-plan-reports-a-differing-key/.openspec.yaml`. Changes: none.

- [x] 2.1 Run the cluster Secret tests and validate the change folder.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_plan.py tests/k8s/test_cluster_secret_push.py tests/k8s/test_cluster_secret_source.py`
  - Verification: `$ uv run devops openspec validate 10383-push-plan-reports-a-differing-key --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10383-push-plan-reports-a-differing-key` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/k8s/test_cluster_secret_plan.py -k blocking_key` and post the pass result in one comment on #10383.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
