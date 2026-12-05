# Proposal: #5250

## Why

The test suite does not enforce the program allowlist: 29 `@pytest.mark.live` binary names remain across 67 marks in `tests/`, the OpenSpec contract test that starts the real `openspec` CLI skips during CI shards, `docs/TESTING.md` states an inaccurate `freezegun` reason ("unmaintained") and cites deleted `devops ci` rows, and ADR 0007 is out of date after the removal of `devops ci` (#8041, #8042, #8578).

## What Changes

- Add `tests/support/live_marks.py` defining `LIVE_ALLOWLIST`, `LIVE_EXTERNAL_ALLOWLIST`, and `check_live_marks`, and invoke `check_live_marks(items)` in `tests/conftest.py` `pytest_collection_modifyitems` for items under `tests/` so any unlisted `@pytest.mark.live(...)` fails collection with `pytest.UsageError`.
- Defer removal of the host skip (`_missing_live_binary`) and external live marks to `#8639`, and defer removal of the implicit `git` allowance in `_is_allowed_process` to `#8655`.
- Add the `openspec_contract` pytest marker in `pyproject.toml`, update the `live` marker description to note the allowlist collection error, deselect `openspec_contract` in default runs in `tests/conftest.py`, allow `openspec` under `openspec_contract` in `_is_allowed_process`, move `tests/openspec/test_openspec_contract.py` from `@pytest.mark.live("openspec")` to `@pytest.mark.openspec_contract`, add `make test-openspec` to `Makefile`, register `make:test-openspec` in `src/devops_cli/roadmap/runner_tools.py`, and run `make test-openspec` in `.github/workflows/ci.yml` (`static` job) after `make test-bwrap`.
- Update `openspec/specs/check-definitions/spec.md` to name `test-openspec` and `make test-openspec`.
- Update `docs/TESTING.md` to state the allowlist rule (`LIVE_ALLOWLIST`, `LIVE_EXTERNAL_ALLOWLIST`), name `make test-bwrap` and `make test-openspec`, remove "unmaintained" from the `freezegun` note while keeping the frozen monotonic clock reason, and cite the new ADR.
- Supersede ADR 0007 with `docs/adr/0056-tests-double-edges-and-ratchet-programs.md`, update ADR 0007 (`status: superseded`, `superseded-by: ["0056"]`, `Status History`), update `docs/adr/README.md` via `uv run devops docs generate`, move all `ADR 0007` citations in `src/`, `tests/`, `.github/`, and `docs/` (`TESTING.md`, `SERVICE_PATTERNS.md`, `SDLC.md`), and update `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` count/token comment in `src/devops_cli/config/constants.py`.
- Add `tests/roadmap/test_live_allowlist.py` verifying `LIVE_ALLOWLIST`, `LIVE_EXTERNAL_ALLOWLIST`, and `check_live_marks`.

## Capabilities

### Modified Capabilities

- `check-definitions`: include `test-openspec` in the Makefile target requirement and `make test-openspec` in the CI `Static Analysis` job requirement.

## Impact

- Collection under `tests/` stops immediately with `pytest.UsageError` if a new or edited test adds `@pytest.mark.live(...)` for a program outside `LIVE_ALLOWLIST | LIVE_EXTERNAL_ALLOWLIST`.
- The `Static Analysis` CI job runs `make test-openspec` with `node_modules/.bin` on `PATH` so `openspec_contract` no longer skips in CI.
- ADR 0056 replaces ADR 0007 in `src/`, `tests/`, and `docs/`, triggering normal `adr_hash` re-evaluation by roadmap alternatives on next run; owner merges the pull request per `docs/adr/README.md` merge order.

## Feasibility

- Verified AST scan of `tests/` on `origin/main` (excluding `test_hermetic_floor.py`): exact union is 29 binaries matching the 14 base tools in `LIVE_ALLOWLIST` (all present in `RUNNER_TOOLS` with source `BASE` or `DEVTOOLS`) and 15 external tools in `LIVE_EXTERNAL_ALLOWLIST`.
- Verified `node_modules/.bin/openspec` runs when `npm ci --ignore-scripts` has run in CI (`static` job already runs `npm ci --ignore-scripts`).
- Verified 41 lines in `src/` and `tests/` reference `ADR 0007` (`git grep -n -E 'ADR 0007|0007-tests-double' -- src tests .github`).

## Existing Tool Considered

The alternatives check of 2026-12-04 records `not-applicable` for class `test`. `pytest` provides collection hooks and markers, and lacks a built-in allowlist ratchet for `@pytest.mark.live(...)` arguments. Adding `LIVE_ALLOWLIST`, `LIVE_EXTERNAL_ALLOWLIST`, `check_live_marks` in `tests/support/live_marks.py`, and `tests/roadmap/test_live_allowlist.py` costs roughly 5,000 tokens to build and under one day of work with no new dependencies.
