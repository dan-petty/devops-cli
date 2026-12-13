# metric-instruments Specification

## ADDED Requirements

### Requirement: The parked items gauge is declared and documented

`INSTRUMENTS` SHALL hold `devops_cli_roadmap_parked_items` as a gauge with the unit `1`. Its description SHALL name the labels `repo` and `phase` and say that a parked item is one that neither the stage row nor the implement row takes. `docs/TELEMETRY.md` SHALL list the gauge with its kind and unit.

#### Scenario: The instrument list holds the parked gauge
- **WHEN** a test reads `INSTRUMENTS` and `docs/TELEMETRY.md`
- **THEN** it finds `devops_cli_roadmap_parked_items` as a gauge with the unit `1`, and the document lists it

### Requirement: The stalled items description names the parked item

The description of `devops_cli_roadmap_stalled_items` SHALL say that a Ready or Planned item that neither the stage row nor the implement row selects is parked and is not stalled. `docs/TELEMETRY.md` SHALL hold the same text.

#### Scenario: The stalled description names parked items
- **WHEN** a test reads the description of `devops_cli_roadmap_stalled_items` and `docs/TELEMETRY.md`
- **THEN** both contain the word `parked`
