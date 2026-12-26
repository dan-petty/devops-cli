# Tasks

## 1. The pods of the metrics row share the traffic reads

Kind: behavior. Changes: `src/devops_cli/github/metrics.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/telemetry/instruments.py`, `tests/commands/test_roadmap_metrics_traffic_hold.py`, `tests/github/test_github_metrics.py`.

- [x] 1.1 Write the tests of two rounds of `devops roadmap metrics`, each with an empty process memory, with a shared store that answers and with one that does not
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_metrics_traffic_hold.py`
- [x] 1.2 Hold the complete reads in the shared cache for the ACL user `sweep`, and in the memory of the process for each other user
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_metrics_traffic_hold.py tests/github/test_github_metrics.py`

## 2. The telemetry document

Kind: documents. Changes: `src/devops_cli/docs/generator.py`, `docs/TELEMETRY.md`.

- [x] 2.1 Name the store `traffic` in the row of the brain reads, and say how long the row holds a refusal
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
- After the release: measure the requests of the job `roadmap-metrics` with the status `none` for each repository over 3 hours.
