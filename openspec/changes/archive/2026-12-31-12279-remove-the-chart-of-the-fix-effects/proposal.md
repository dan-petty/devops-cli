# Proposal: #12279

## Why

The chart "Fix effects with 95% intervals" of the weekly project review puts an interval around the wrong value. Its point is the value after the fix. Its interval is of the change between before and after, which is a difference or a ratio. With #12275 the intervals of this chart type are visible, so the reader would see a wrong bar (#12279).

## What Changes

- The chart goes. The table "Improvements and their effect" of the same section has each field of an effect, so no fact is lost.
- The column of the interval in this table says that it is of the change.
- The change fits one pull request, together with #12275, which changes the same files.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-self-improvement`: the scenario of the offline rebuild no longer names the points of the effects.

## Impact

- Changed: `page.py`, `figures.py`, `presentation.py` and `data.py` of `src/devops_cli/roadmap/project_review/`, and the test of the rebuild.
- No new dependency, setting, token or network access.

## Feasibility

**Premise verdict:** holds

- `effect.py` calculates `ci95_half_width` from the interval of a difference (`_change_in_means`) or of a ratio (`np.exp(coef ± z * se)`, `_ratio_stat`). `_effect_figure_rows` added it to the value after the fix.
- `EffectRow` stores only the half width, not the change and its bounds, so a correct chart needs new stored fields.

## Existing Tool Considered

This is a deletion of project code. No tool applies.
