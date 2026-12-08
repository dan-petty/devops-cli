# Proposal: #8544

## Why

Previously, `fit_to_budget` in `src/devops_cli/roadmap/adr.py` dropped older ADRs in force when all full entries exceeded `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`, logged a warning, and omitted them from `adr_hash_of` and `_confirmed_adr`. Each new ADR eventually forced a cap bump or supersession even though the older decisions remain in force (#8544).

## What Changes

- Change `fit_to_budget` to return `AdrBudget(full, indexed)` holding the newest whole ADR entries that fit alongside `ADR NNNN: <title>` index lines for all older ADRs in force within `max_tokens`.
- Pass all ADRs in force (`read_adrs(store)`) into `AlternativesTools`, `_verdict_check`, and `adr_hash_of` in `src/devops_cli/roadmap/alternatives.py`, and add `AlternativesTools.read_adr(number)` so the model can read any indexed ADR in force on demand while rejecting numbers not in force.
- Update `src/devops_cli/ai/tasks/roadmap_alternatives.md`, the `assert_adr_budget_headroom` guard in `tests/roadmap/test_roadmap_adr.py`, and the comment above `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` in `src/devops_cli/config/constants.py` so headroom checks the newest ADR in force rather than all entries in full.
- Fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-alternatives/adr`: Index older ADRs under the token cap, expose `read_adr`, confirm cited indexed ADRs, and hash all ADRs in force.
- `roadmap-adr-budget`: Guard headroom against the newest ADR in force and keep comment parity with it.

## Impact

- No ADR in force leaves the alternatives check, and new ADRs no longer require raising `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` for older records.

## Feasibility

Verified `Adr.entry` in `src/devops_cli/roadmap/adr.py` already begins with `ADR NNNN: <title>` (`Adr.index_line`), `AlternativesTools` in `src/devops_cli/roadmap/alternatives.py` exposes per-item tools via `tools()`, and live `docs/adr/` holds 39 ADRs in force with newest ADR 0062 at 264 tokens.

## Existing Tool Considered

None. As recorded on `#8544`, no open tool fits ADR entries to a token budget, indexes the rest, and reads one ADR on demand; tiktoken counts tokens only. No internal code is deleted; estimated upkeep matches existing `AlternativesTools` and ADR helpers.
