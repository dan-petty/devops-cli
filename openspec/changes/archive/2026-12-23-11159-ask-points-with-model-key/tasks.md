# Tasks

## 1. Behavior

- [x] 1.1 Add the failing test: the phase that asks is the container that holds the model key in the template, and its stderr holds the decision record
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_alternatives_adr_conflict.py`
- [x] 1.2 Move the question to the `agent` phase, write its job lines to stderr, and add the logger of the decision records to `_LINE_LOGGERS`
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_roadmap_alternatives_adr_conflict.py tests/roadmap/test_roadmap_alternatives_publish.py tests/roadmap/test_job_result.py`

## 2. Documents

- [x] 2.1 Name the default modes in the setting text, and say where each point runs in `docs/roadmap/decision-points.md` and `docs/roadmap/alternatives.md`
  - Verification: `$ uv run devops docs check`
