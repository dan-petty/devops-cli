# Tasks

## 1. The exit status of the sweep (behavior)

- [x] 1.1 Write the tests of an outage in `tests/commands/test_roadmap_sweep_guards.py`
  - Verification: `$ uv run pytest -q -n 0 tests/commands/test_roadmap_sweep_guards.py`
- [x] 1.2 Keep with each failed part whether it is transient, and end the sweep with status 75
  - Verification: `$ uv run pytest -q -n 3 tests/commands/test_roadmap_sweep_guards.py tests/roadmap/test_roadmap_sweep.py tests/telemetry/test_roadmap_sweep_gauges.py`

## 2. The failure class (behavior)

- [x] 2.1 Write the tests of the class in `tests/roadmap/test_roadmap_network_failure.py`
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/test_roadmap_network_failure.py`
- [x] 2.2 Add `is_outage`, set it, and give the class `network`
  - Verification: `$ uv run pytest -q -n 3 tests/roadmap/test_roadmap_failure.py tests/roadmap/test_roadmap_alternatives_infra_retry.py tests/github`

## 3. The texts (documents)

- [x] 3.1 State the rule in the documents and in the WorkflowTemplate
  - Verification: `$ uv run devops docs check`
