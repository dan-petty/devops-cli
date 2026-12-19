# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_alternatives_adr_conflict.py tests/config/test_decision_point_settings.py`
- [x] 1.2 Add the point, register it and ask it in the check
  - Verification: `$ uv run pytest tests/roadmap -q`

## 2. Documents

- [x] 2.1 Update docs/roadmap/decision-points.md
  - Verification: `$ uv run devops docs check`
