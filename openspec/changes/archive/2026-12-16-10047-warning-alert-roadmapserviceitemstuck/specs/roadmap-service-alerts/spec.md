# Spec Delta

## MODIFIED Requirements

### Requirement: A stuck item warns and is named

`RoadmapServiceItemStuck` SHALL fire when the stalled item count of a repository and phase is above 0 for 1 hour. The rule SHALL read `devops_cli_roadmap_stalled_items` through `max by (repo, phase)`, so two series of one repository and phase give the count once. Its summary SHALL name the repository, the phase and the count of stalled items. Its description SHALL say that an item that neither the stage row nor the implement row takes is parked and does not count.

#### Scenario: Two pod series during a roll
- **WHEN** `promtool test rules` evaluates two series of 28 for one repository and phase
- **THEN** the alert fires with the value 28, and its summary names 28

#### Scenario: A Blocked item over a day
- **WHEN** `promtool test rules` evaluates `devops_cli_roadmap_stalled_items` with a value above 0 for 1 hour
- **THEN** the alert fires and its summary names the count

#### Scenario: A Ready item with a plan
- **WHEN** `promtool test rules` evaluates stalled items in phase `planned` over 1 hour
- **THEN** the alert fires

#### Scenario: A Ready item with no plan
- **WHEN** `promtool test rules` evaluates stalled items at 0
- **THEN** the alert stays quiet

#### Scenario: Three parked planned items
- **WHEN** `promtool test rules` evaluates `devops_cli_roadmap_stalled_items` at 0 and `devops_cli_roadmap_parked_items` at 3 for phase `planned` over 1 hour
- **THEN** the alert stays quiet

#### Scenario: An item under a day
- **WHEN** `promtool test rules` evaluates stalled items for under 1 hour
- **THEN** the alert stays quiet

#### Scenario: A series of another job
- **WHEN** `promtool test rules` evaluates the same series with `job="devops-cli"`
- **THEN** the alert stays quiet
