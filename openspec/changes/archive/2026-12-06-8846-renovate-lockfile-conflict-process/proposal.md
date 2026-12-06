# Proposal: #8846

## Why
Issue #8846 notes that when a Renovate pull request fails `renovate/artifacts` (`uv.lock` resolution fails), no documented procedure in `docs/ROUTINE_TASKS.md` or `docs/SDLC.md` defines how maintainers and agents classify the failure, update `.github/renovate.json`, verify the rules, and ship the fix in a dedicated pull request.

## What Changes
- `docs/ROUTINE_TASKS.md` adds section `7. Renovate Lockfile Conflict Resolution` and a troubleshooting row in section `4. Failure Recovery & Troubleshooting Matrix`.
- `docs/SDLC.md` adds a cross-reference under `Automated Dependency Updates (.github/renovate.json)` linking to the workflow in `docs/ROUTINE_TASKS.md`.
- Sets `skip_specs: true` in `.openspec.yaml` because documentation updates change no observable CLI or service behavior.

## Capabilities
- None (`skip_specs: true`).

## Impact
Maintainers and agents have one authoritative runbook for diagnosing and fixing Renovate `uv.lock` conflicts without pushing directly to `renovate/*` branches or downgrading runtime pins.

## Feasibility
- Inspected `docs/ROUTINE_TASKS.md` and `docs/SDLC.md`: both files exist and hold the routine maintenance and Renovate governance rules.
- `uv run devops docs check`, `vale docs/ROUTINE_TASKS.md docs/SDLC.md`, and `uv run pre-commit run rumdl-check --files docs/ROUTINE_TASKS.md docs/SDLC.md` verify command names, file paths, anchors, and ASD-STE100 style.
- Fit: one pull request.

## Existing Tool Considered
Uses existing repository Markdown docs (`docs/ROUTINE_TASKS.md`, `docs/SDLC.md`) and documentation checks (`devops docs check`, `rumdl`, `vale`). No new tool or code is needed.
