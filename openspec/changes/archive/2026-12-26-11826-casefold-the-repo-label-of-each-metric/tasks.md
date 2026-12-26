# Tasks

## 1. The label and its readers

Kind: behavior. Changes: `src/devops_cli/telemetry/tracer.py`, `src/devops_cli/roadmap/project_review/`, `tests/`.

- [x] 1.1 Casefold the labels `repo` and `repository` of each exported metric.
  - Verification: `$ uv run pytest tests/commands/test_roadmap_repository_names.py tests/telemetry/test_telemetry_instruments.py`
- [x] 1.2 Give the casefolded name to each PromQL query of a project review.
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_dispatch.py tests/roadmap/project_review/test_review_sre.py`

## 2. The documents

Kind: docs. Changes: `src/devops_cli/docs/generator.py`, `docs/TELEMETRY.md`.

- [x] 2.1 Name each exported metric in the text about the `repo` label.
  - Verification: `$ uv run devops docs check`
