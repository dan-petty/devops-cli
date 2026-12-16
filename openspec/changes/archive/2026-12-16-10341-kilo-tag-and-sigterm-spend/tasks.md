# Tasks

## 1. Behavior: the model name and the gateway URL

- [x] 1.1 Write failing tests for a tagged model and for a run with no gateway URL in `tests/roadmap/stage/test_roadmap_stage_engine_kilo.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py`
- [x] 1.2 Remove only a provider prefix, and start no run with no base URL.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py`

## 2. Behavior: the spend of a SIGTERM stop

- [x] 2.1 Write failing tests for the output of a stopped child and for the spend of a Kilo run that a SIGTERM stops.
  - Verification: `$ uv run pytest -n 4 tests/core/test_process.py tests/roadmap/stage/test_roadmap_stage_engine_kilo.py`
- [x] 2.2 Keep the output of a child that a signal stops, and record its spend in the engine.
  - Verification: `$ uv run pytest -n 4 tests/core/test_process.py tests/roadmap/stage/test_roadmap_stage_engine_kilo.py`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
