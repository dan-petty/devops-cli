# Tasks

## 1. The spans

Kind: behavior. Changes: `src/devops_cli/roadmap/run.py`, `src/devops_cli/roadmap/item_trace.py`, `src/devops_cli/server/service.py`, `tests/`.

- [x] 1.1 Give the spans of a round `RepoRef.span_attributes`, and delete `_repo_span_attributes`.
  - Verification: `$ uv run pytest tests/commands/test_roadmap_repository_names.py tests/roadmap/test_roadmap_run_job_rows.py`
  - Verification: `$ git grep -n -e 'service.repo"' -e '_repo_span_attributes' -- src/` finds no match.

## 2. The log records

Kind: behavior. Changes: `src/devops_cli/commands/roadmap_jobs.py`, `src/devops_cli/roadmap/sweep.py`, `src/devops_cli/telemetry/logging_bridge.py`, `tests/`.

- [x] 2.1 Enter `repo_scope` in the sweep and the metrics run, and add the filter to the OpenTelemetry handler.
  - Verification: `$ uv run pytest tests/commands/test_roadmap_repository_names.py tests/telemetry/test_telemetry_logging_bridge.py`

## 3. The specs and the documents

Kind: docs. Changes: `openspec/specs/`, `src/devops_cli/docs/generator.py`, `docs/TELEMETRY.md`.

- [x] 3.1 Name the VCS attributes and the two commands.
  - Verification: `$ git grep -nw 'service\.repo' -- openspec/specs/` finds only the requirement of `repository-names` that forbids it.
  - Verification: `$ git grep -n RepoWorker -- src/ openspec/specs/` finds no match.
