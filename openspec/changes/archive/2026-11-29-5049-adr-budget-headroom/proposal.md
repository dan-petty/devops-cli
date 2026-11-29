# Proposal: #5049

## Why
`CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` is `8192`, while the 33 ADRs in force in `docs/adr/` hold `9675` tokens of titles and options. Because `fit_to_budget` keeps newest ADRs up to the cap, 9 older ADRs in force are left out of the alternatives prompt with only a log warning and no guard test fails before merge. Closes #5049.

## What Changes
- Raise `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` from `8192` to `10700` (measured `9675 + 1000`, rounded up to the next 100 tokens), remaining within an eighth (`16000`) of the `128000`-token planner context window.
- Update the comment above `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` in `src/devops_cli/config/constants.py` to record the exact count of ADRs in force (`33`), their token count (`9675`), and the `1000`-token margin.
- Add ADR headroom and comment-parity guard tests in `tests/roadmap/test_roadmap_adr.py` and the limit-class window ceiling test in `tests/roadmap/test_roadmap_limit_classes.py`.

## Capabilities
- `roadmap-adr-budget` (added): add `ADR budget headroom` and `ADR budget comment parity` requirements.

## Impact
- Alternatives checks receive all 33 ADRs in force without dropping `ADR 0029`–`ADR 0040` or `ADR 0001`–`ADR 0005`.
- Future ADR additions that leave less than 1,000 tokens under the cap fail `tests/roadmap/test_roadmap_adr.py`.
- Rollback: `git revert`.

## Feasibility
- Measured on `origin/main` via `adr_of` and `count_tokens`: `in_force=33`, `tokens=9675`, `kept=24` at cap `8192`.
- Ceiling of `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` (`window` class in `tests/roadmap/test_roadmap_limit_classes.py`): `DEFAULT_AI_IMPLEMENT_CONTEXT_WINDOW // 8 = 16000`; `10700 <= 16000`.

## Existing Tool Considered
- Uses existing `devops_cli.roadmap.adr` (`adr_of`, `fit_to_budget`) and `devops_cli.ai.context_budget.count_tokens`. No open tool measures repo ADR entry tokens against a repo-internal constant cap.
