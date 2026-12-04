## MODIFIED Requirements

### Requirement: Jev decides the proposal fields
With `roadmap.intake.jev` set to `on`, intake SHALL ask Jev through `build_agent` using one output model holding `IntEnum` rubrics (`ValueLevel`, `EffortLevel`), pick-one `type`, and `list` field `duplicates`, without `priority` or `asyncio.run`. Setting `off` SHALL not call Jev, and `off` SHALL remain the default.

#### Scenario: Jev gives the fields
- **WHEN** the setting is `on` and Jev answers with a confidence of 0.90 or more
- **THEN** the proposal holds the type, Value and Effort of the answers, `ModelProposal.priority` defaults to empty unless set, and the `triage` model is not called

#### Scenario: The title gives the type
- **WHEN** the title of the candidate has a Conventional Commit type
- **THEN** the request holds no type question

#### Scenario: The setting is off
- **WHEN** the setting is `off`
- **THEN** `build_intake_model()` returns the model of the `intake` task and no Jev request is made

#### Scenario: The old bool is refused
- **WHEN** the setting is the bool `true`
- **THEN** the settings fail to validate

#### Scenario: The variable sets the mode
- **WHEN** the variable `DEVOPS_CLI_ROADMAP_INTAKE_JEV` is `shadow`
- **THEN** the loaded setting is `shadow`

#### Scenario: Enum and list answers
- **WHEN** `JevFake` answers `value`, `effort`, `type`, and one shortlist option in `duplicates`
- **THEN** `JevIntakeModel.propose` populates `ModelProposal` with the matching level names, type label, and possible duplicate without calling the triage model

### Requirement: A Jev failure falls back to the triage model
When the setting is `on` and a Jev request fails, times out, misses an asked answer (`UnexpectedModelBehavior`), or gives a choice or score confidence below 0.60, intake SHALL fall back to the `triage` model, log a warning, and count `fallback`, raising no `KeyError`. A Jev proposal SHALL count `jev` per asked field.

#### Scenario: Jev is unavailable
- **WHEN** the gateway answers a Jev request with status 503
- **THEN** the `triage` model decides the proposal and the fields count `fallback`

#### Scenario: Jev is not sure
- **WHEN** a choice or score answer has a confidence of 0.40
- **THEN** the `triage` model decides the proposal

#### Scenario: Partial reply of intake
- **WHEN** `JevFake` omits one of the asked intake answers
- **THEN** `JevIntakeModel.propose` falls back to the `triage` model without raising `KeyError`
