# Proposal: Remove the host skip and move the external live marks (#8639)

## Why

`tests/conftest.py` skips any `@pytest.mark.live(...)` test when its binary is missing from `PATH`, hiding unexecuted tests in CI, while `LIVE_EXTERNAL_ALLOWLIST` holds 15 external programs pending migration from ADR 0056.

## What Changes

- Empty `LIVE_EXTERNAL_ALLOWLIST` in `tests/support/live_marks.py`, promote `curl`, `jq`, `kubectl`, `promtool`, and `ps` (all `RUNNER_TOOLS` `DEVTOOLS` entries present on test hosts) to `LIVE_ALLOWLIST`, and admit external live programs in `check_live_marks` only when the test carries an opt-in suite marker (`record`, `k8s`, or `browser`).
- Remove `_missing_live_binary` and its host-skip loop from `tests/conftest.py`, keeping only the `bwrap` capability skip, and deselect `browser` in default runs.
- Register the `browser` marker in `pyproject.toml`, add `make test-browser` in `Makefile`, and add a `Browser` CI job on stock `ubuntu-latest` (`timeout-minutes: 2`, no install step) in `.github/workflows/ci.yml`. Copy `kubectl` alongside `promtool` in `test-shard` via `.github/actions/devtools-commands`.
- Move all 15 external marks according to ADR 0056: delete duplicate `ast-grep` CSS tests; move `openspec` contract cases to `@pytest.mark.openspec_contract` and `make test-openspec`; move `golangci-lint` config verify to `@pytest.mark.record`; fake `pre-commit` and `copier` via `process_fake` / `stage_pre_commit`; remove `zsh` from `test_devcontainer.py` and `runner_tools.py`; mark Playwright cases with `@pytest.mark.browser` and remove Chrome skip blocks.
- Update `src/devops_cli/roadmap/runner_tools.py`, `docs/TESTING.md`, `docs/adr/0056-tests-double-edges-and-ratchet-programs.md`, `tests/roadmap/test_live_allowlist.py`, and `tests/invariants/test_hermetic_floor.py`.

## Impact

- No test skips for a missing program in any `Tests & Coverage` shard.
- No new dependencies and no workflow install steps.
