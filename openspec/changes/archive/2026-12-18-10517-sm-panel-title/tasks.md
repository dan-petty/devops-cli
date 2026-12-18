# Tasks

## 1. Find the SM activity panel by its new title

Kind: behavior.

- [x] 1.1 Give the panel of the fixture tree and the case of `tests/commands/k8s/test_k8s_check.py` the title `GPU SM activity and occupancy`, so two tests fail.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_check.py`
- [x] 1.2 Name the same title in the two cases of `src/devops_cli/k8s/dashboard_queries/llm-stack.yaml`.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_check.py`

## Workflow follow-up

- Pending an agent: after this change and dan-petty/homelab#1725 merge, run `devops k8s check` on the homelab `main` branch and post one comment that says if a finding names `llm-stack.json`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
