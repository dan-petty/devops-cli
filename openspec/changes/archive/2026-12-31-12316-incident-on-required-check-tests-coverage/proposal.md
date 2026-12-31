# Proposal

## Why

The required check `Tests & Coverage` failed on `main` at `78c76ce` in shard 3, where `tests/commands/test_brain_endpoint_visibility.py::test_a_private_session_reads_its_repository_and_the_owner_scope` received no records (#12316). The shared `brain_endpoint` fixture raises the client timeout to 60 s (`tests/support/fakes/brain_endpoint.py:27,109-111`) but leaves the server budget at its 8 s default (`src/devops_cli/config/defaults.py:1214`). Under host load, `search_brain` reaches the budget before the entries and index tiers finish, and `_run_tiers` leaves those tiers out (`src/devops_cli/roadmap/brain_service.py:860-875,914-917`), so the response is empty.

## What Changes

- Raise `roadmap.brain.server_budget_seconds` for the duration of the `brain_endpoint` fixture by setting `DEVOPS_CLI_ROADMAP_BRAIN_SERVER_BUDGET_SECONDS` to 30.0 s, below the fixture's 60 s client timeout and above the default tier limits of 2 s and 3 s.
- Set `skip_specs: true` in `.openspec.yaml`: this is a test-only edit with no observable behavior change for a consumer, so it carries no spec delta.

No test is added or left out as a gap: the existing focused visibility test is the proof, and a test of the fixture's own value would test a helper that only tests use. The command that shows the result is `uv run pytest -n 4 tests/commands/test_brain_endpoint_visibility.py`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. No requirement changes; `skip_specs: true` records this.

## Impact

Only `tests/support/fakes/brain_endpoint.py`, which every test that requests the `brain_endpoint` fixture uses. No product code, command, option or message changes.

This change fits one pull request.

## Feasibility

The premise holds. The fixture sets only the client timeout (`tests/support/fakes/brain_endpoint.py:27,109-111`); `search_brain` reads `settings.roadmap.brain.server_budget_seconds` (`src/devops_cli/roadmap/brain_service.py:917`) and `_run_tiers` keeps only futures done at that deadline (`src/devops_cli/roadmap/brain_service.py:873`); the default is 8.0 s (`src/devops_cli/config/defaults.py:1214`). The visibility filter already admits the session repository and the owner scope (`src/devops_cli/roadmap/brain_visibility.py:121-129`). `load_settings` reads environment variables outside the config cache, so a fixture `setenv` takes effect (`src/devops_cli/config/settings.py:4193-4205`). The focused module passed locally: `uv run pytest -n 4 tests/commands/test_brain_endpoint_visibility.py` reported `57 passed in 29.17s`.

**Premise verdict:** holds

## Existing Tool Considered

The issue alternatives check records `none` and found no tool: this is a project-specific test harness defect. The written cost is one constant and one environment variable in the shared fixture, and one focused test run.
