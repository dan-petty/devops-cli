# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for the loader, the 3 points, the registry bound and the default modes
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_soft_cap_points.py`
- [x] 1.2 Write failing tests for the decision and the outcome of fix-checks, fix-conflict and refine
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_fix_checks.py tests/roadmap/steps/test_roadmap_step_fix_conflict.py tests/roadmap/refine/test_roadmap_refine_trust.py -k "decision or soft_cap or extension or extended"`
- [x] 1.3 Add the points, the loader, the setting and the wiring of the 3 caps
  - Verification: `$ uv run pytest tests/roadmap tests/config`

## 2. Documents

- [x] 2.1 Add the points to the catalogue and regenerate the settings and telemetry documents
  - Verification: `$ uv run devops docs generate --check`
- [x] 2.2 Add the capability `roadmap-soft-cap-points`
  - Verification: `$ uv run devops openspec validate`
