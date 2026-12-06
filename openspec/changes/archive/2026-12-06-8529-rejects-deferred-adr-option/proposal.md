# Proposal: #8529

## Why
`rejects()` in `src/devops_cli/roadmap/adr.py` counts a `Considered Options` item that says `deferred until <condition>.` as a refusal of the tool that the option names, contradicting `docs/adr/README.md`.

## What Changes
- Skip options matching the documented `deferred until <condition>.` form in `rejects()`.
- Keep legacy ADR options that do not use `deferred until` (including the ADR 0018 `agent-sandbox` census replay case) behaving as before.
- Add parametrized tests in `tests/roadmap/test_roadmap_adr.py` for ADR 0041 `Mastercard/restapi` and a synthetic record with deferred and rejected options.

## Capabilities
- `roadmap-alternatives/verdicts`: Exclude `deferred until <condition>.` options from ADR refusal matching in `rejects()`.

## Impact
`src/devops_cli/roadmap/adr.py`, `tests/roadmap/test_roadmap_adr.py`, and `openspec/specs/roadmap-alternatives/verdicts/spec.md`.

## Feasibility
Confirmed against `src/devops_cli/roadmap/adr.py` and `docs/adr/0041-opentofu-holds-the-repository-settings.md`.

## Existing Tool Considered
The alternatives check of 2026-12-05 records `none` with no tool found. The fix adds `_DEFERRED_OPTION` and `_says_deferred` to the existing `rejects()` helper with zero new parser code or dependencies.
