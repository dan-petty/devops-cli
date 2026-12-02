# Proposal: #7972

## Why
`.github/workflows/copilot-setup-steps.yml` previously triggered only when `.github/workflows/copilot-setup-steps.yml`, `.github/actions/devtools-commands/**`, or `.devcontainer/Dockerfile` changed. Its steps also read `.github/actions/setup-toolchain/**`, `uv.lock`, `pyproject.toml`, `.node-version`, `package.json`, `package-lock.json`, and `.pre-commit-config.yaml`, allowing broken changes to setup inputs to merge untested and fail first in Copilot cloud agent sessions.

## What Changes
- Add `.github/actions/setup-toolchain/**`, `uv.lock`, `pyproject.toml`, `.node-version`, `package.json`, `package-lock.json`, and `.pre-commit-config.yaml` to both `push.paths` and `pull_request.paths` in `.github/workflows/copilot-setup-steps.yml`.
- Document the step that reads each path and why it starts a run in comments directly above each `paths` entry.

## Capabilities
### Modified Capabilities
- `ci-gate-rows`: `copilot-setup-steps.yml` triggers on every setup input file and records the owning step in inline comments.

## Impact
- `.github/workflows/copilot-setup-steps.yml`.

## Feasibility
Confirmed by reading `.github/workflows/copilot-setup-steps.yml` steps (`setup-toolchain`, `actions/setup-node`, `npm ci --ignore-scripts`, `devtools-commands`, `pre-commit install --install-hooks`) and `.github/actions/setup-toolchain/action.yml`.

## Existing Tool Considered
No existing tool checks workflow `paths` filters against every file read by workflow steps (alternatives verdict `none`). `actionlint`, `zizmor`, and `docs` validation verify the updated workflow without adding code or tests (`docs/TESTING.md`).
