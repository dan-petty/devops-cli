# Tasks

## 1. The digest

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_jobdigest.py`, `src/devops_cli/roadmap/brain_upkeep.py`, `src/devops_cli/roadmap/brain_proposals.py`, `src/devops_cli/roadmap/brain_durable.py`, `src/devops_cli/config/constants.py`.

- [x] 1.1 Write the tests of the key, the entries, the conflicts, the deleted notes, the order and the limits.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_jobdigest.py` (the tests fail before task 1.2)
- [x] 1.2 Add the module and call it at the end of the repair step.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_jobdigest.py tests/roadmap/test_roadmap_brain_daily.py`
- [x] 1.3 Give each new constant its limit class.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_limit_classes.py`

## 2. The purge

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_purge.py`.

- [x] 2.1 Keep the time to live of a digest, and write no digest that ended.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_purge.py`

## 3. The documents

Kind: docs. Changes: `SECURITY.md`, `docs/CLUSTER.md`, `docs/roadmap/jobs.md`.

- [x] 3.1 Name the digest, its reader and its limits.
  - Verification: `$ uv run devops docs check`
