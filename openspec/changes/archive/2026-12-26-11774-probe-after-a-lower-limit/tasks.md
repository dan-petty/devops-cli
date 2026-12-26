# Tasks

## 1. The probe round

Kind: behavior. Changes: `src/devops_cli/roadmap/run.py`, `tests/roadmap/`.

- [x] 1.1 Run one probe round of a job that is past a lowered limit with no retry time.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_ledger_retry_after.py tests/roadmap/test_roadmap_run_failure_ledger.py`

## 2. The spec and the document

Kind: docs. Changes: `openspec/specs/roadmap-service-limits/spec.md`, `docs/CLUSTER.md`.

- [x] 2.1 Delete the digest rule and add the probe round of a lowered limit.
  - Verification: `$ git grep -n -e 'digest rule' -- openspec/specs/ docs/CLUSTER.md src/ tests/roadmap/` finds no match.
