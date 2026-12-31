# Tasks

## 1. Keep the fake endpoint tests off the real client timeout

Kind: other (test-only edit). Reads: `tests/support/fakes/brain_endpoint.py:1-107`, `src/devops_cli/roadmap/brain_client.py:236`, `src/devops_cli/config/defaults.py:1228`, `tests/commands/test_brain_endpoint_visibility.py:117-177`, `tests/commands/test_brain_memory_push.py:43-57`, `tests/roadmap/test_brain_client.py:216-247`. Changes: `tests/support/fakes/brain_endpoint.py`.

- [x] 1.1 In `tests/support/fakes/brain_endpoint.py`, add `_CLIENT_TIMEOUT_SECONDS: Final = 60.0` beside the token constants, and in the `brain_endpoint` fixture after the three `monkeypatch.setenv` calls at lines 103-105 import `devops_cli.roadmap.brain_client` and call `monkeypatch.setattr(brain_client, "DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS", _CLIENT_TIMEOUT_SECONDS)`. Do not change `src/devops_cli/config/defaults.py`, `src/devops_cli/roadmap/brain_client.py` or `tests/commands/test_brain_endpoint_visibility.py`; add no skip, xfail or marker.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_brain_endpoint_visibility.py`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_client.py -k "limit"` (2 passed; the client timeout case keeps its test-body 0.05 s value and the production default stays 10.0 s)
  - Verification: `$ uv run ruff check tests/support/fakes/brain_endpoint.py && uv run ruff format --check tests/support/fakes/brain_endpoint.py`

## 2. Prove the delay probe and that the fixture covers the incident

Kind: other (temporary edits to test files, each reverted). Reads: `tests/commands/test_brain_endpoint_visibility.py:117-134,170-177`, `tests/support/fakes/brain_endpoint.py:90-107`. Changes: none in the final tree.

- [x] 2.1 Slow-endpoint probe on the base without task 1.1. Temporarily add `import threading` and `threading.Event().wait(10.5)` at the start of `run` in the `endpoint` fixture of `tests/commands/test_brain_endpoint_visibility.py` (lines 132-134). On the base the case fails with the incident's assertion; with task 1.1 it passes. Revert the probe lines and commit nothing of them.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_endpoint_visibility.py::test_a_private_session_reads_its_repository_and_the_owner_scope` (1 failed without the fixture change on `assert [] == [('entry:own-...r', 'public')]`, measured `1 failed in 15.54s`; 1 passed with the fixture change, measured `1 passed in 14.99s`)
  - Verification: `$ ! git grep -n "threading.Event().wait(10.5)" tests/commands/test_brain_endpoint_visibility.py`
- [x] 2.2 Run the full visibility file and the client limit tests after the probe line is reverted, with task 1.1 in place.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_brain_endpoint_visibility.py tests/roadmap/test_brain_client.py -q` (all pass)
  - Verification: `$ git status --short` (the only changed file is `tests/support/fakes/brain_endpoint.py` before commit)

## 3. Validate this change folder

Kind: other. Reads: `openspec/config.yaml`. Changes: none.

- [x] 3.1 Validate the change with the repository validator. The command prints `valid` and no INFO line.
  - Verification: `$ openspec validate 12264-incident-on-required-check-tests-coverage --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12264-incident-on-required-check-tests-coverage` after every task is ticked and the checks pass. The archive writes `openspec/specs/test-brain-endpoint/spec.md`.
- Pending an agent: on `main` after the merge, run `uv run pytest -n 4 tests/commands/test_brain_endpoint_visibility.py tests/roadmap/test_brain_client.py -q` and post in one comment on #12264 the pass counts of the two files and any failure.
