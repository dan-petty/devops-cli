# Design

## Decisions
- Raise `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` to `10_700` (`9675 + 1000` rounded up to 100), leaving 1,025 tokens of headroom above the 33 ADRs in force while staying well below the `16_000`-token (`128_000 // 8`) limit-class ceiling.
- Keep `fit_to_budget` whole-entry truncation unchanged and implement a test guard helper `assert_adr_budget_headroom(adrs, *, cap, margin=1000)` that calls `fit_to_budget(adrs, max_tokens=cap - margin)` so any headroom loss names the exact ADRs that would be dropped once headroom shrinks below `margin`.
- Verify the comment on `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` in `src/devops_cli/config/constants.py` matches the live count and token total in `docs/adr/`.

## Rejected alternatives
- Trimming `Considered Options` entries in accepted ADRs was rejected because it weakens evidence for `rejected` verdicts.
- Raising the cap to the `16_000` ceiling leaves less room for body and comment prompt slices.
