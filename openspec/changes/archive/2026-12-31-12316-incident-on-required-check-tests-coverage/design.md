# Design

## Context

See `proposal.md` - Why. The `brain_endpoint` fixture (`tests/support/fakes/brain_endpoint.py:92-111`) runs the real endpoint app in process and raises only the client timeout to 60 s (`tests/support/fakes/brain_endpoint.py:27,109-111`). The server side of a search still uses `roadmap.brain.server_budget_seconds` (`src/devops_cli/roadmap/brain_service.py:917`), whose default is 8.0 s (`src/devops_cli/config/defaults.py:1214`). `_run_tiers` waits for remote tiers only until that budget and drops futures that are not done (`src/devops_cli/roadmap/brain_service.py:873`).

## Goals / Non-Goals

**Goals:**

- Keep the entries and index tiers inside the deadline when the test host is loaded, so the visibility test receives its records.

**Non-Goals:**

- Changing the product default server budget or the visibility filter.
- Changing the test's assertions or the fake store.

## Decisions

- Set `DEVOPS_CLI_ROADMAP_BRAIN_SERVER_BUDGET_SECONDS` to 30.0 s through `monkeypatch.setenv` in the shared `brain_endpoint` fixture, with a module constant beside `_CLIENT_TIMEOUT_SECONDS` (`tests/support/fakes/brain_endpoint.py:27`). The value is below the fixture's 60 s client timeout, leaving margin for the response, and above the default tier limits of 2 s and 3 s so the validator in `src/devops_cli/config/settings.py:2354-2361` accepts it. `monkeypatch` restores the variable after each test. `load_settings` reads variables outside the config cache (`src/devops_cli/config/settings.py:4193-4205`), so no cache reset is needed.
- Rejected: change `allowed_visibility`. It already admits the session repository, the owner scope and the named scope (`src/devops_cli/roadmap/brain_visibility.py:121-129`), and the focused module passes locally with the current filter.
- Rejected: raise the product default in `src/devops_cli/config/defaults.py:1214`. The incident is a loaded test host, not a product budget fault, and changing a product setting alters observable behavior.
- Rejected: patch only the focused test. The shared fixture is the source of the client timeout, and every test that uses it faces the same server budget.

## Risks / Trade-offs

- [A loaded host exceeds 30 s too] -> The value is below the 60 s client timeout and well above the 8 s default; the alternative of an unbounded wait is not possible because a tier deadline is the product's fail-soft design.
- [Other tests rely on a short budget through the same fixture] -> Only the default changes inside tests that do not set the variable; a test that sets the variable itself through `monkeypatch` runs after this fixture and overrides it.
