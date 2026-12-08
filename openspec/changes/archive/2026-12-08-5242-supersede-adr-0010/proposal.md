# Proposal: #5242

## Why

ADR 0010 (`2026-10-23`) is 9,120 words long and contradicts current repository state: plan pull requests can now merge before code, `tools.lock` and `devops ci` / `devops openspec check` were removed (#6555, #8578 / #8042), and OpenSpec is pinned in root `package.json` (#6409). Per `docs/adr/README.md`, a concise superseding record replaces an out-of-date record in force.

## What Changes

- Add ADR 0062 (`docs/adr/0062-openspec-changes-plan-each-item.md`) with `kind: tool`, `supersedes: ["0010"]`, `issue: 5242`, `tracker: 5233`, keeping active rules, rejected options, and `devops pr check-readiness` checks in under 1,000 words.
- Mark ADR 0010 `status: superseded` with `superseded-by: ["0062"]` and add its Status History line without altering its body hash.
- Update active references to ADR 0010 across `src/`, `tests/`, `.gitignore`, `.pre-commit-config.yaml`, `openspec/config.yaml`, `openspec/specs/roadmap-alternatives/verdicts/spec.md`, `docs/SDLC.md`, `docs/agent/README.md`, and `docs/roadmap/alternatives.md`, update the `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` count/token comment in `src/devops_cli/config/constants.py`, and regenerate `docs/adr/README.md`.

## Capabilities

- `roadmap-alternatives/verdicts` (modified): generalize the ADR adoption scenario from `ADR 0010` to `an ADR`.

## Impact

- Reduces total tokens of ADRs in force under `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` while keeping the `>= 1,000`-token headroom.
- Updates code/doc citations so `tests/invariants/test_adr_superseded_citations.py` passes cleanly.

## Feasibility

- Verified `docs/adr/0061` is the highest existing record on `origin/main`, making `0062` the next free number.
- Verified `release-please-config.json` keeps type `refactor` visible for changes touching comments/docstrings under `src/devops_cli/`.
- Verified baseline in-force ADR count (`39`) and token total (`10,263`) against `12,200` cap.

## Existing Tool Considered

- Uses pinned OpenSpec (`@fission-ai/openspec` 2.3.0 in `package.json`) and MADR 4 format (`docs/adr/README.md`); introduces no new tool.
