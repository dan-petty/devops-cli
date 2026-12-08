# Proposal: #9135

## Why
Standardizing `devops-cli` on Python 3.15.2 and the latest `uv` (`0.13.13`, `astral-sh/setup-uv@v10.4.2`) eliminates Python 3.14 testing and keeps the runtime, container images, devcontainer, and developer toolchains aligned across `dan-petty` repositories.

## What Changes
- Set `requires-python = ">=3.15"`, `.python-version` to `3.15.2`, Ruff `target-version = "py315"`, Mypy `python_version = "3.15"`, and `ty` `python-version = "3.15"`.
- Remove unused dev dependency `cel-expr-python==0.1.4` and the optional `lua` (`lupa==2.8`) extra from `fakeredis` (which lacks Linux `cp315` binary wheels) so all 271 locked packages install from binary wheels with `--no-build`.
- Rewrite `ValkeyCacheTier.unlink_if_expiring` via `ValkeyClient.unlink_if_expiring` using atomic `WATCH` + `PTTL` + `MULTI/EXEC UNLINK` instead of Lua so both `unlink_if_expiring` tests continue running without `lupa`.
- Remove the `fakeredis` Lua-dependent tests (`tests/valkey/test_valkey_contract.py` Lua scenarios, `RequestWindows` fake-Lua tests in `tests/roadmap/test_shared_state.py`, and the `eval` line in `tests/commands/test_valkey.py`).
- Upgrade `Dockerfile` (`python:3.15-slim-trixie@sha256:08a4c22c92b79ec821a7ad49768480039ee5b7accac3955228e75366e30abc8e` and `python3.15` paths), `.devcontainer/Dockerfile` (`--python /usr/bin/python3.15`), `python/copier.txt`, `.github/actions/setup-toolchain/action.yml`, `.github/workflows/{ci,publish,release-merge,service-image-test}.yml`, `.pre-commit-config.yaml`, `.github/ISSUE_TEMPLATE/bug_report.yml`, and docs.
- Update sandbox test fixtures and MCP tool listing snapshot to follow `DEFAULT_SANDBOX_IMAGE` (`python:3.15-slim`).

## Capabilities
- `python-minor-source`: `devops-cli` runs and tests solely on Python 3.15.2 with `uv 0.13.13`.

## Impact
- Drops Python 3.14 support and testing; all container images, workflows, lockfiles, and docs target Python 3.15.2.
- All 271 locked dependencies install cleanly from binary wheels on Python 3.15.2 without needing `gcc`.

## Feasibility
Verified locally on CPython 3.15.2: `uv sync --locked --all-groups --all-extras --no-build`, `ruff check`, `mypy --python-version 3.15 --strict src/`, `hadolint`, `actionlint`, `zizmor`, `devops docs check`, and 25,340+ pytest cases pass.

## Existing Tool Considered
Standard `uv` (`0.13.13`), `astral-sh/setup-uv` (`v10.4.2`), official `python:3.15-slim-trixie` base image, and native Valkey `WATCH`/`MULTI/EXEC` transactions cover this migration with no custom build tooling.
