# Design

## Decisions
- Group both counts by `point` and divide them in LogQL. This needs no join by decision id, because the outcome line holds the point and the result.
- Filter the outcome lines to the 3 soft-cap points. A later point that writes outcome lines does not join the panel by chance.
- Two panels, not one: a count and a share have two units, and the dashboard rules ask for one unit in a panel.
- The panels read the same containers as the panel of the rule and model agreement.

## Rejected alternatives
- Count only the `decision` lines: an extension that fails looks the same as one that works.
- A Prometheus counter: it holds no result of the run.
