# Proposal: #7222

## Why

`docs/guidelines/agentic-jobs.md` rule `AW-G3` and `docs/adr/0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md` line 70 state that a model verdict never marks a pull request ready, contradicting `AGENTS.md` rule 6 and `openspec/specs/roadmap-pr-review/spec.md` (#7222).

## What Changes

- Update rule `AW-G3` in `docs/guidelines/agentic-jobs.md` to state that a model verdict alone never closes an item and never merges, can hold a draft, and serves as one input alongside passed checks and draft readiness when marking a pull request ready.
- Add ADR `0057` amending section `Steps and verdicts` of ADR `0049` (`status: accepted` with `body-hash`, linking `0049` <-> `0057` via `amends` / `amended-by` and `Status History`), update `docs/adr/README.md`, and keep `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` and its comment accurate.
- Leave `openspec/specs/roadmap-pr-review/spec.md` unchanged (`skip_specs: true`).

## Capabilities

None. This change aligns documents and ADRs with existing `roadmap-pr-review` behavior (`skip_specs: true`).

## Impact

- Docs: `docs/guidelines/agentic-jobs.md`, `docs/adr/0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md`, `docs/adr/0057-ready-mark-uses-checks-draft-readiness-and-verdict.md`, `docs/adr/README.md`
- Config comment / cap (if ADR tokens cross margin): `src/devops_cli/config/constants.py`

## Existing Tool Considered

None. Documentation and ADR alignment (#7222; `alternatives.verdict: not-applicable`).
