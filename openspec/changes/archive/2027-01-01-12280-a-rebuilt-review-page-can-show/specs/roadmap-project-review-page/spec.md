# Spec Delta

## ADDED Requirements

### Requirement: Name order for equal subsystem counts
The chart `chart-si-config-limits` of the project review page SHALL order its subsystems by the number of checked settings in each subsystem, in descending order, and SHALL order subsystems with the same number of checked settings by their name, in ascending order. The chart SHALL hold at most 12 subsystems.

#### Scenario: Two subsystems with equal counts
- **WHEN** the page builder receives checked settings of two subsystems that have the same total number of settings, one named `roadmap.zulu` and one named `roadmap.alpha`
- **THEN** the `labels` of chart `chart-si-config-limits` list `roadmap.alpha` before `roadmap.zulu`

#### Scenario: Tied subsystems at the 12-row cut
- **WHEN** the page builder receives checked settings of more than 12 subsystems that each hold the same number of settings
- **THEN** the `labels` of chart `chart-si-config-limits` hold 12 rows and are the 12 names that come first in ascending name order

### Requirement: Same chart across hash seeds
Two processes with a different `PYTHONHASHSEED` SHALL build the same chart `chart-si-config-limits` from the same checked settings. Its `labels` and its `datasets` SHALL hold the same order and the same values in both processes.

#### Scenario: Two hash seeds give the same chart
- **WHEN** a test builds the chart from one set of checked settings of more than 12 tied subsystems in one subprocess with `PYTHONHASHSEED=1` and in another with `PYTHONHASHSEED=2`
- **THEN** both subprocesses print the same `labels` and the same `datasets` for chart `chart-si-config-limits`
