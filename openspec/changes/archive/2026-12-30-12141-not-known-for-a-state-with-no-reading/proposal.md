# Proposal: #12141

## Why

The weekly review shows a value with no reading as healthy. On 2026-12-29 the tile "Peak window burn rate" had the value `-` and the state "OK", and the tile "SLOs met" had "0 / 5" and "OK". The performance line of the executive summary had "OK" with no CI run. A reader of an SRE page cannot tell "healthy" from "not measured". `docs/DESIGN.md` has the state "Not known" for this case (F2, T6), and the review and the terminal do not use it. The charts of the review also use status colors and more than 3 colors for their series, which C7 does not permit.

## What Changes

- Each tile of the review with the value `-` has the state "Not known" with the dashed circle. A summary state is "OK" only when the page has each reading that can change it.
- The executive summary and the section summaries name a value with no reading. They do not count it as 0.
- An SLO with no event has no error budget. Its full budget is a result of the calculation and not a reading. An SLO with too few events has no verdict in the tiles.
- A readiness check that is partly met has its own count, and its repository is "Warn".
- The trend chart has a gap for a week with no reading. Before, the next value moved into that week.
- A CI duration with no reading draws no bar.
- The metric summary counts the metrics that rose or fell, and the grades have the names of their jobs. Both read a key that no row has.
- `StatusRole` has the role `UNKNOWN`. The terminal prints `? Not known` for it, and for a state word that has no role.
- A chart has at most 3 colored series and one neutral series. No series has a status color. A chart with one series uses the text color, and the failure chart puts each class after the third one in "Other".
- The change deletes `_priority_color` and `_SI_FAILURE_COLORS`. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-project-review-page`: the state of a value with no reading, and the colors of the chart series.
- `console-output`: a fifth status role.

## Impact

- Changed: `src/devops_cli/roadmap/project_review/`, `src/devops_cli/output/`, `web/src/` with its built bundle, and their tests.
- The next review page looks different: one text color replaces the colors of the charts with one series. A published page keeps its text and each color that its data names. It loads the shared bundle, so the labels of its bars get the halo.
- The tile "SLOs met" of the headline row says "Fail" for a breached SLO, as the tile of the SLO section did before. It said "Warn".
- No new dependency, setting, token or network access.

## Feasibility

**Premise verdict:** holds

- `presentation.py` compared `(max_burn or 0) > 1.0`, so a burn rate with no reading was "OK". `summaries.py` gave "OK" to the performance line with no CI run.
- The new tests fail on the base commit e5cafd31b: 19 of 32 failed before the change.
- The review of 2026-W50, drawn with its readings removed, showed "100.0%" and "OK" for the lowest error budget, "0" and "OK" for the alerts, and "Recorded 0 commits".

## Existing Tool Considered

The status mark, its shape and its color are in the design layer from #12137. The page has Chart.js, whose bars leave out a `null` value. The change adds no tool.
