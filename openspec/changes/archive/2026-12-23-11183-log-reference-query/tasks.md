# Tasks

## 1. Behavior

- [x] 1.1 Add the failing test: the JSON line of the Job pod holds the query of the permalink
  - Verification: `$ uv run pytest -n 0 tests/roadmap/references/test_reference_step.py -k job_pod`
- [x] 1.2 Carry the query on `Reference` and write it in the line of mode `plan`
  - Verification: `$ uv run pytest -n 2 tests/roadmap/references tests/roadmap/test_roadmap_alternatives_references.py`

## 2. Documents

- [x] 2.1 Give the new line in `docs/roadmap/alternatives.md`, and the fit steps in `docs/roadmap/decision-points.md`
  - Verification: `$ uv run devops docs check`
