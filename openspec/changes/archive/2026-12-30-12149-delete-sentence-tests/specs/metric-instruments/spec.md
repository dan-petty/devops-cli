# Spec Delta

## MODIFIED Requirements

### Requirement: The intake outcome counter is declared and documented
`INSTRUMENTS` SHALL hold the counter `devops_cli_roadmap_intake_candidates_total` (unit `1`, attributes `repo` and `result`). The `result` SHALL be `placed`, `duplicate`, `skipped` or `failed`. `docs/TELEMETRY.md` SHALL list the counter. One repository SHALL add 4 series.

#### Scenario: The registry and the document list the counter
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both list `devops_cli_roadmap_intake_candidates_total`, and the registry gives the kind counter with the unit `1`

### Requirement: The inbox gauge is declared and documented
The instruments module SHALL declare `devops_cli_roadmap_inbox_items` as a gauge with unit `1` and list it in `INSTRUMENTS`. The telemetry document SHALL list the gauge with its kind and unit.

#### Scenario: The instrument list holds the inbox gauge
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** the registry and the document list `devops_cli_roadmap_inbox_items` with the kind Gauge and the unit `1`

### Requirement: The parked items gauge is declared and documented

`INSTRUMENTS` SHALL hold `devops_cli_roadmap_parked_items` as a gauge with the unit `1`. `docs/TELEMETRY.md` SHALL list the gauge with its kind and unit.

#### Scenario: The instrument list holds the parked gauge
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** it finds `devops_cli_roadmap_parked_items` as a gauge with the unit `1`, and the document lists it

## REMOVED Requirements

### Requirement: The step seconds histogram is declared and documented
**Reason**: The requirement states the declaration of a metric and a copied count in its description.
**Migration**: The requirement "Each step of a stage round adds its seconds" holds the name, the attributes and the values of the samples. `uv run devops docs check` compares `docs/TELEMETRY.md` with the registry.

### Requirement: The decision point duration and failed instruments are declared and documented
**Reason**: The requirement states the declaration of two metrics and a copied count in each description.
**Migration**: The requirements "Each decision adds its duration" and "Each failed request counts by class" of `decision-workflows` hold the names, the labels and the largest count of series. `uv run devops docs check` compares `docs/TELEMETRY.md` with the registry.

### Requirement: The implement series are counted in the text of the instrument
**Reason**: The requirement states a copied count in the description of a metric. The copy is wrong: it names 3 steps, and the implement row sends the one step `publish`.
**Migration**: The requirement "The implement job sends the seconds of its publish" holds the step and its results, and `tests/telemetry/test_roadmap_intake_implement_metrics.py` reads the sample.

### Requirement: Person cause telemetry and alerts
**Reason**: The scenario reads only the declaration of three metrics. No code sends the outflow counter or the age gauge, and the test passed all the same.
**Migration**: The requirement "Person cause inflow counter starts at zero" holds the counter that the code sends. The requirement "The person cause inflow alert is a rule of the product file" of `product-monitoring-content` holds the alert.

### Requirement: Telemetry docs keep instance-id rule without stale Job list
**Reason**: The requirement states a sentence of a page and words that the page must not hold. A correct sentence with the word CronJob made the test fail.
**Migration**: The requirement "The metric Resource reads the configured instance" of `command-telemetry` holds the behavior of `service.instance.id`. `uv run devops docs check` compares the page with its generator.

### Requirement: The last success gauge description names the process start time
**Reason**: The requirement states words of the description of a metric. No program reads the description, so only a correct new wording made the test fail.
**Migration**: The requirement "Brain task last success starts at the process start" holds the behavior of the gauge.

### Requirement: The stalled items description names the parked item
**Reason**: The requirement states words of the description of a metric. No program reads the description, so only a correct new wording made the test fail.
**Migration**: The requirement "The metrics row counts parked items apart from stalled items" of `project-metrics-dashboard` holds the behavior of the two gauges.

### Requirement: The AI counter texts name their labels
**Reason**: The requirement states words of the description of a metric. No program reads the description, so only a correct new wording made the test fail.
**Migration**: The capability `ai-spend-pricing` holds the labels `request_type` and `served` of the samples, and its tests read them.

### Requirement: The stalled items description names a throttle wait
**Reason**: The requirement states words of the description of a metric. No program reads the description, so only a correct new wording made the test fail.
**Migration**: The requirement "The metrics row omits an item that waits behind a throttle" of `project-metrics-dashboard` holds the behavior of the gauge.

### Requirement: The stalled items description names an open dependency
**Reason**: The requirement states words of the description of a metric. No program reads the description, so only a correct new wording made the test fail.
**Migration**: The requirement "The metrics row omits an item with an open dependency" of `project-metrics-dashboard` holds the behavior of the gauge.

### Requirement: The conflict gauge description names the active-peer rule
**Reason**: The requirement states words of the description of a metric. No program reads the description, so only a correct new wording made the test fail.
**Migration**: The requirement "The conflict gauge counts only active pairs" of `project-brain/endpoint` holds the rule, and `tests/roadmap/test_brain_state_metrics.py` reads the gauge.
