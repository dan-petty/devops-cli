# Proposal: #5237

## Why
ADR 0004 and ADR 0014 contradict current workflows (`update-prs.yml`, `release/*` rulesets, strict policy, `copilot-pass`, and pre-push checks) and leave only superseded status on ADR 0012's required-checks rules. Consolidating live merge-gate rules into one accepted record keeps the active ADR set accurate and within the alternatives token cap (#5049).

## What Changes
- Add ADR 0043 (`docs/adr/0043-required-checks-and-main-ruleset-gate-merges.md`, `status: accepted`) superseding ADR 0004 and ADR 0014.
- Mark ADR 0004 and ADR 0014 `status: superseded` with `superseded-by: ["0043"]` and dated `Superseded by ADR 0043.` entries in `Status History`.
- Add rule 18 (`GitHub App Key Placement`) to `SECURITY.md` and link it from ADR 0043.
- Move active citations of ADR 0004 and ADR 0014 in `.github/workflows/` and live documentation (`docs/SDLC.md`, `docs/roadmap/plan-check.md`, `RELEASE_CYCLE.md`) to ADR 0043.
- Regenerate `docs/adr/README.md` via `devops docs generate`.

## Capabilities

### New Capabilities
- `merge-gate-adr`: Consolidates main ruleset requirements, aggregate CI checks, release-PR skew checks, AI Scan/Copilot settings, and fast pre-push checks into ADR 0043 while moving App-key placement to `SECURITY.md` rule 18.

### Modified Capabilities
- None.

## Impact
- `docs/adr/`: ADR 0043 added; ADR 0004 and ADR 0014 marked superseded; `docs/adr/README.md` regenerated.
- `SECURITY.md`: rule 18 added.
- `.github/workflows/{ci,fail-to-pass,pr-title}.yml`, `docs/SDLC.md`, `docs/roadmap/plan-check.md`, `RELEASE_CYCLE.md`: citations moved to ADR 0043.

## Feasibility
Confirmed against live GitHub ruleset `21466414` (`main`), `SECURITY.md`, `.github/workflows/`, and invariant tests (`tests/invariants/test_adr_records.py`, `tests/invariants/test_adr_superseded_citations.py`, `tests/roadmap/test_roadmap_alternatives.py`). Verified that `test_only_update_prs_holds_actions_write_permission_and_ci_dispatches` is already absent from the codebase and follow-up issue `#7756` is already filed (`OPEN`) to replace `devops gh branch-protection`.

## Existing Tool Considered
Uses MADR 4 (`docs/adr/README.md`, #5225) and existing OpenSpec/docs validation tools; no code or custom tooling needed.
