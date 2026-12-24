# Tasks

## 1. Count a refused command as fallback

- [x] 1.1 Write `test_a_command_that_valkey_refuses_counts_fallback` in `tests/roadmap/stores/test_brain_issues.py`, with a list at the key prefix that gives the reply WRONGTYPE, and see it fail with the result `source`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/stores/test_brain_issues.py -k refuses`
- [x] 1.2 In `_refusal`, count `source` only when the process has no shared tier, and remove `shared_tier_down()` from `src/devops_cli/valkey/tiered.py`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/stores/test_brain_issues.py tests/valkey/test_tiered.py`
- [x] 1.3 Correct the live checks of the cache password in the spec `llm-valkey`
  - Verification: `$ kubectl -n devops get workflowtemplate roadmap-split -o jsonpath='{.spec.templates[*].container.env[?(@.name=="DEVOPS_CLI_VALKEY_PASSWORD")].name}'` prints the name one time
