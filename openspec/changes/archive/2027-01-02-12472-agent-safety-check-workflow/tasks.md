# Tasks

## 1. The workflow

Kind: behavior. Changes: `.github/workflows/agent-safety-check.yml`, `.github/renovate.json`, `tests/invariants/test_agent_safety_check.py`.

- [x] 1.1 Write the failing tests of the access, the container, the page of the run, the exit status and the image update
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_agent_safety_check.py`
- [x] 1.2 Write the workflow and the Renovate rules
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_agent_safety_check.py`

## 2. The guide

Kind: documentation.

- [x] 2.1 Write the guide, and link it from the README, the docs index, the nav and the SDLC
  - Verification: `$ grep -n "AGENT_SAFETY_CHECK.md" README.md docs/index.md docs/SDLC.md .nav.yml`

## Workflow follow-up

- Pending a person: read the report on the page of the run, review the diff and merge the pull request.
