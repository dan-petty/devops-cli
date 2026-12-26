# Tasks

## 1. The spec agrees with the template

Kind: docs. Changes: `openspec/specs/roadmap-refine-pods/spec.md`.

- [x] 1.1 Correct the semaphore key and the time after a success, and replace the sizes with their rule.
  - Verification: `$ git grep -nE 'key .agent.|secondsAfterSuccess: 3600|[0-9]+m CPU|[0-9.]+[MG]i' -- openspec/specs/roadmap-refine-pods/spec.md` (prints nothing)
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_roadmap_refine_template.py`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
