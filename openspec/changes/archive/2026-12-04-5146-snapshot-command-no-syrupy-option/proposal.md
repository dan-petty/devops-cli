# Proposal: #5146

## Why
`docs/TESTING.md` directs contributors to pass `--snapshot-file-lock` when updating syrupy snapshots and claims the option is required. Pinned syrupy `7.0.3` has no `--snapshot-file-lock` option (`pytest` exits with `unrecognized arguments: --snapshot-file-lock`) and instead locks amber snapshot files automatically when `pytest-xdist` distributes work.

## What Changes
- Replace `uv run pytest <test-file> --snapshot-update --snapshot-file-lock` in `docs/TESTING.md` with `uv run pytest <test-file> --snapshot-update`.
- Replace the claim that `--snapshot-file-lock` is required and remove the outdated `syrupy/issues/1237` link with the accurate note that syrupy locks the amber snapshot file by itself when `pytest-xdist` distributes work.

## Capabilities
- `docs-snapshot-command`: Document the supported `uv run pytest <test-file> --snapshot-update` command and automatic xdist amber file locking in `docs/TESTING.md`.

## Impact
- Documentation only (`docs/TESTING.md`).

## Feasibility
- Confirmed via `uv run pytest -h | grep -i snapshot`: `--snapshot-file-lock` does not exist in syrupy `7.0.3`, while `--snapshot-file-lock-timeout` confirms `"Locking is enabled automatically when xdist is distributing work."`

## Existing Tool Considered
- Uses existing `syrupy` `7.0.3` automatic locking under `pytest-xdist` and validates via `uv run devops ci --check --only docs`. No new code or tool is needed.
