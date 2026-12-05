## 1. Tests

- [x] 1.1 Update existing `person_steps` expectations for the four moved steps and add failing tests in `tests/github/onboard/test_onboard_rows.py` and `tests/commands/test_repos_onboard.py` for agent steps, person steps, step format, and section order.

## 2. Implementation & Docs

- [x] 2.1 Add `AgentStep` and `agent_steps` to `model.py`, move the four steps in `baseline.py` and `service_rows.py`, update `run.py` and `service_onboard.py`, and update `docs/repos/onboard.md`.

## 3. Verification

- [x] 3.1 Run `pytest -n 0 tests/github/onboard tests/commands/test_repos_onboard.py tests/invariants/test_living_specs.py`, `ruff`, `mypy`, `devops docs check`, and `openspec validate`.
