# Design

## Context

See `proposal.md` - Why. `_search` calls `_brain("search", WORD, *args)` and keeps only `records` (`tests/commands/test_brain_endpoint_visibility.py:146-153`). `_brain` invokes the CLI with `--json` and parses the answer (`tests/commands/test_brain_endpoint_visibility.py:140-144`). `BrainSearch.value()` prints `records`, `tier`, and `unavailable` when a tier failed (`src/devops_cli/roadmap/brain_service.py:215-224`). `search_brain` builds `unavailable` from the per-tier answered flags, including `entries` (`src/devops_cli/roadmap/brain_service.py:934-943`). `_entries_records` catches `BrainStoreError` and logs `The entries tier of the project brain failed: %s` at DEBUG on `devops_cli.roadmap.brain_service` (`src/devops_cli/roadmap/brain_service.py:844-856`). The test file uses in-process `CliRunner` and the in-process endpoint, so both the command and the server log in the test process.

## Goals / Non-Goals

**Goals:**

- Make `_search` fail with an `AssertionError` that names the unavailable part and the tier when a search is partial or unavailable.
- Make the failure report of any test in the file contain the DEBUG lines of `devops_cli.roadmap`, including the cause of a failed tier.

**Non-Goals:**

- Changing the brain search product behavior, its `unavailable` contract, or the command exit code.
- Changing the assertions of individual tests or the fixture server budget.
- Adding a committed test of `_search` or of log capture.

## Decisions

- Read the search answer once in `_search` and assert `not answer.get("unavailable")` and `answer.get("tier") != "unavailable"` before building the hit list. Put both `unavailable` and `tier` in the assertion message. This makes the failed assertion itself name `entries` when the entries tier fails and `unavailable` when the index tier is unavailable, with the values from the command's JSON.
- Add an autouse fixture to `tests/commands/test_brain_endpoint_visibility.py` that calls `caplog.set_level(logging.DEBUG, logger="devops_cli.roadmap")`. Pytest prints captured log records in the failed-test report. A probe with this fixture printed `DEBUG devops_cli.roadmap.brain_service ... boom-text` under `Captured log call` on a failed assertion. `caplog` is a built-in pytest fixture and the repository already uses it (`tests/commands/test_brain_endpoint_writes.py:333-355`).
  - Rejected: a custom log handler in the test file. `caplog` already captures records and prints them in the failure report, and the alternatives check of #12323 records it `in-use`; a custom handler adds code and maintenance for the same behavior.
  - Rejected: passing `caplog` into `_search` and appending `caplog.text` to the assertion message. The failed-test report already has a `Captured log call` section with the same DEBUG lines, and a signature change on `_search` touches every caller for no extra information.
  - Rejected: raising the global log level in `pyproject.toml`. The pytest configuration applies to every test, while the issue is the diagnostic output of this test file.

## Risks / Trade-offs

- A test in this file deliberately expects a search with an unavailable tier: none exists today; `test_the_name_of_the_store_user_opens_nothing_without_its_login` (`tests/commands/test_brain_endpoint_visibility.py:334-369`) calls the command directly and does not use `_search`. If a later test needs an unavailable search, it calls the command directly instead of `_search`.
- `caplog` captures records from threads started by `_run_tiers`; the probe confirmed records from the in-process loggers, and the module run confirms the fixture does not alter test outcomes.
- The failure of 2026-12-31 had no known cause; this change makes the next occurrence self-describing and does not claim to fix the intermittent fault.
