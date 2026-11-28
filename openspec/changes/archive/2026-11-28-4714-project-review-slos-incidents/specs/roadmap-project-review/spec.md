# Specification: roadmap-project-review (#4714)

## ADDED Requirements

### Requirement: SLO math for the review window
The project review SHALL compute the events, the bad events, the budget, the budget used and the burn rate of each SLO for the review window from the SLI query of the Sloth spec, with `{repo}` and the review window in place of `{{.window}}`.

#### Scenario: Three bad events in five events
- **WHEN** A fixture gives 5 events and 3 bad events at an objective of 0.99.
- **THEN** `data.json` holds the burn rate 60 and the SLO row says `low sample`.

### Requirement: Low-sample rule
The review MUST mark an SLO as low sample and SHALL add no incident section when its long window holds fewer than 20 events.

#### Scenario: Nineteen events in the long window
- **WHEN** A fixture gives 19 events in the long window and a burn rate of 14.4.
- **THEN** The SLO row says `low sample` and the review adds no incident section.

### Requirement: Incident from a burn rate
The review SHALL add the incident section when an SLO burn rate is at or above the burn-rate trigger of the review settings for 1 hour or more and the long window holds at least 20 events.

#### Scenario: Burn rate 14.4 with 20 events
- **WHEN** A fixture gives 20 events and a burn rate of 14.4 for 1 hour, with the default burn-rate trigger of 14.4.
- **THEN** The review adds the incident section.

### Requirement: Incident from budget use
The review SHALL add the incident section when an SLO uses 50 % or more of its budget in the review window.

#### Scenario: Half the budget used
- **WHEN** A fixture gives an SLO with 50 % of its budget used and at least 20 events.
- **THEN** The review adds the incident section.

### Requirement: Incident from a revert commit
The review SHALL add the incident section when `main` holds a revert commit in the review window.

#### Scenario: Revert commit on main
- **WHEN** A fixture holds a revert commit on `main` in the review window.
- **THEN** The review adds the incident section and lists that commit in the UTC timeline.

### Requirement: Each SRE number names its query
The review MUST write the PromQL query of each SRE number in `data.json`.

#### Scenario: Query beside each number
- **WHEN** The review renders a fixture with a burn-rate trigger, a release and a revert commit.
- **THEN** Each SRE number in `data.json` has its PromQL query beside it.

### Requirement: SLO table columns and status word
The SLO table SHALL show the SLO, the SLI definition, the objective, the events, the bad events, the SLI, the budget, the budget used, the budget left and the status as a word.

#### Scenario: Met, at risk and breached
- **WHEN** A fixture holds one SLO with more than 25 % of its budget left, one with 0 to 25 % left and one with less than 0 % left.
- **THEN** The table shows the status `met`, `at risk` and `breached`, in that order.

### Requirement: Trigger values from the settings
The review SHALL read each incident trigger threshold from the settings of the review run and SHALL keep the owner values of 2026-11-11 as their defaults.

#### Scenario: A changed trigger threshold
- **WHEN** A review run uses a settings fixture with the burn-rate trigger 10.
- **THEN** The review compares the burn rate with 10 and adds no incident section for a burn rate of 9.

### Requirement: Documented trigger settings
The change SHALL document each incident trigger setting in `docs/CONFIGURATION.md` and `docs/ENV_VARS.md`.

#### Scenario: Generated configuration docs
- **WHEN** `uv run devops docs check` runs after the trigger settings are added.
- **THEN** The command passes and the generated `docs/CONFIGURATION.md` names `roadmap.project_review.incident_triggers` with the owner values.

### Requirement: 7-day stage SLI
The review SHALL compute the 7-day stage SLI of devops-cli from the `query_range` response of the review window.

#### Scenario: Recorded seven-day range
- **WHEN** A recorded `query_range` response gives the good and total counts of the stage window.
- **THEN** The stage SLO row shows the SLI 0.372.

### Requirement: Incident section data
The incident section SHALL hold the summary, the impact with the SLI and the budget used, a UTC timeline, the root cause and the action items, in the tables of `docs/DESIGN.md` T10.

#### Scenario: Timeline in UTC order
- **WHEN** A fixture holds an `ALERTS` change, a release, a `k8s/` commit and an ERROR line in the review window.
- **THEN** The timeline lists the 4 events in UTC order and each action item links an issue or a candidate.
