# Proposal

## Why

`docs/CLUSTER.md` tells the reader that the Service logs two lines (#11849):

- Item 23: the queue of a row and the interval that it gives.
- Item 15: the reason of an item that the row `stage` left out.

The rows run in `devops roadmap sweep` now. There, an `INFO` line of a module logger goes to no handler, so no log holds the two lines. #11846 found the cause and corrected three other lines.

## What Changes

- Item 23 names the gauges `devops_cli_roadmap_row_queue_items` and `devops_cli_roadmap_row_interval_seconds`.
- Item 15 names the label `reason` of `devops_cli_roadmap_stage_total`, and `devops roadmap explain <n>` for the reason of one item.
- The code loses the two lines, their messages, and the process memory that held back the second line.

## Capabilities

### Modified Capabilities

- `roadmap-row-cadence`: a round sends the queue and the interval, and logs no line.
- `roadmap-stage/selection`: a left-out item counts under its reason, and logs no line.

## Impact

- Code: `roadmap/run.py`, `roadmap/stage/stage.py`, `roadmap/stage/stage_left_out.py`, `config/settings.py` (`in_backlog` had one more caller, the removed line) and two messages.
- No metric, label, command or setting changes.

## Feasibility

On 2026-12-27, Prometheus had both gauges for the rows `alternatives`, `implement`, `open`, `refine` and `stage` of one repository from the job `roadmap-sweep`, and `devops roadmap explain` gave the reason why the row `stage` leaves out a sampled item.

## Existing Tool Considered

The two gauges, the label `reason` and `devops roadmap explain` exist. The change adds nothing.
