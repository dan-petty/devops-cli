# Proposal: #8545

## Why
`read_owner_decisions` in `src/devops_cli/roadmap/resolve.py` indexes only ADR 0038 and dated owner comments, missing owner decisions recorded later in `SECURITY.md` (`## Agent Steps`) and `AGENTS.md` (`Only a person`).

## What Changes
- Index the lead rule and each bullet under `SECURITY.md#agent-steps` (`date=2026-12-03`) and the `Only a person` paragraph under `AGENTS.md#rules-for-every-task` (`date=""`), followed by dated owner comments.
- Remove `_read_adr_0038_decisions`, `_ADR_0038_RELATIVE`, `_DEFAULT_ADR_0038`, and `_ADR_DECISION_RE` from `src/devops_cli/roadmap/resolve.py`.
- Update `roadmap-resolve` OpenSpec requirement and tests in `tests/roadmap/test_roadmap_resolve.py`.

## Capabilities
- `roadmap-resolve`: owner-decision index reads `SECURITY.md#agent-steps` and `AGENTS.md#rules-for-every-task`.

## Impact
Question answers see current agent-step and owner-only boundaries instead of stale ADR 0038 text.

## Feasibility
Confirmed against current `SECURITY.md` (`## Agent Steps` stating `2026-12-03`) and `AGENTS.md` (`**Only a person**...` under `## Rules for every task`).

## Existing Tool Considered
No open tool covers domain-specific indexing of `SECURITY.md#agent-steps` and `AGENTS.md#rules-for-every-task` into `OwnerDecision` entries (`alternatives` check verdict: `none`; estimated build and maintenance cost: ~3,000 tokens, ~1 day).
