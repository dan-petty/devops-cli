# Proposal: #8242

## Why

In `#8242`, `devops review verify` hardcodes `verified_by="human"` (`CONST_VERIFIED_BY_HUMAN`) in `src/devops_cli/ai/review/adjudication.py` regardless of who invokes it. Review history and the feedback exporter use `human` as ground truth and exclude `agent` (`CONST_VERIFIED_BY_AGENT`), so verdicts recorded by agent callers currently mix into person ground-truth metrics.

## What Changes

- Update `_record_verdict` in `src/devops_cli/ai/review/adjudication.py` to record `CONST_VERIFIED_BY_AGENT` when `is_agent_caller()` is true and `CONST_VERIFIED_BY_HUMAN` when it is false (leaving `UNVERIFIED` resets as `None`).
- Update module and function docstrings in `src/devops_cli/ai/review/adjudication.py` to name both an agent and a person as verdict callers.
- Amend ADR `0053` (`docs/adr/0053-review-findings-come-from-tools-sandbox-checked-facts.md` `## Status History`) and update `docs/SELF_IMPROVEMENT.md` and `CONTEXT.md` to record that `devops review verify` records `agent` or `human`, that agent verdicts count in neither tier of review history or the feedback exporter, that a second agent check does not promote an agent verdict, and that only a human verdict is ground truth.
- Update `tests/commands/test_review_adjudication.py` and `tests/ai/test_review_verification.py` so existing human-caller tests use `person_caller`, and add explicit `agent_caller` and `person_caller` tests for `verified_by` attribution and documented counting rules.

## Capabilities

### Modified Capabilities

- `review-session`: `devops review verify` records `verified_by="agent"` when invoked by an agent caller (`is_agent_caller()` true) and `verified_by="human"` when invoked by a person caller (`is_agent_caller()` false).

## Impact

- Modified source: `src/devops_cli/ai/review/adjudication.py`.
- Modified documentation: `docs/adr/0053-review-findings-come-from-tools-sandbox-checked-facts.md`, `docs/SELF_IMPROVEMENT.md`, `CONTEXT.md`.
- Modified tests: `tests/commands/test_review_adjudication.py`, `tests/ai/test_review_verification.py`.

Does this change fit one pull request? Yes, caller attribution in adjudication and its documentation updates belong together.

## Feasibility

Confirmed in source:
- `src/devops_cli/ai/review/adjudication.py:186` hardcodes `CONST_VERIFIED_BY_HUMAN`.
- `src/devops_cli/core/caller.py:79` provides `is_agent_caller()`, and `src/devops_cli/config/constants.py` provides `CONST_VERIFIED_BY_AGENT` and `CONST_VERIFIED_BY_HUMAN`.
- `src/devops_cli/ai/review/history.py:148` and `src/devops_cli/ai/review/exporter.py:203` already exclude `agent` from both tiers and count only `human` verdicts.

## Existing Tool Considered

Uses the repository's existing caller detection (`is_agent_caller()`) and verdict constants (`CONST_VERIFIED_BY_AGENT`, `CONST_VERIFIED_BY_HUMAN`); no external tool applies (~2,000 tokens to implement).
