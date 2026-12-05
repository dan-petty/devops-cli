# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `intake.proposal` registry, cuts data, config ignore, shadow decision record/join, and off mode.
  - Kind: behavior.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/intake/test_intake_proposal_point.py`
- [x] 1.2 Implement `INTAKE_PROPOSAL`, register in `REGISTRY` / `POINT_CUTS`, remove legacy counter/setting/constants, and update shadow recording.
  - Kind: behavior.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/intake/test_intake_proposal_point.py tests/roadmap/test_roadmap_decision_point.py tests/roadmap/test_roadmap_decision_table.py tests/roadmap/intake/test_roadmap_intake_jev.py tests/roadmap/intake/test_roadmap_intake_jev_shadow.py`

## 2. ConfigMap and Documentation

- [x] 2.1 Remove `intake.jev` from ConfigMap, update intake & decision-points docs, regenerate docs, and pass `make lint`.
  - Kind: other.
  - Verification: `$ make lint`
