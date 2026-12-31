# Spec Delta

## ADDED Requirements

### Requirement: Shadow mode writes one decision record for each candidate
In mode `shadow`, intake SHALL write one decision record of the point `intake.proposal` for each candidate whose `triage` reply it accepts. It SHALL count the record one time in `devops_cli_decision_point_total`, with `point="intake.proposal"` and `mode="shadow"`. When Jev answers, the record SHALL have the resolver `model`. When Jev gives no usable answer, or when the cuts are of another model than the model in use, the record SHALL have the resolver `fallback` and no band.

#### Scenario: Jev answers for one candidate
- **WHEN** the setting is `shadow`, intake accepts the `triage` reply for one candidate, and Jev answers
- **THEN** the log holds one decision record of the point `intake.proposal`, and the counter holds one count with `point="intake.proposal"`, `resolver="model"` and `mode="shadow"`

## MODIFIED Requirements

### Requirement: A Jev failure falls back to the triage model
When the setting is `on` and a Jev request fails, times out, misses an asked answer (`UnexpectedModelBehavior`), or gives a choice or score confidence below 0.60, intake SHALL fall back to the `triage` model and log a warning with the reason, raising no `KeyError`. The result line of the intake job SHALL count the fallback in `fallbacks`.

#### Scenario: Jev is unavailable
- **WHEN** the gateway answers a Jev request with status 503
- **THEN** the `triage` model decides the proposal and the log holds a warning with the reason
- **AND** the result line of the candidate in the intake job has `fallbacks=1` and `first_pass=false`

#### Scenario: Jev is not sure
- **WHEN** a choice or score answer has a confidence of 0.40
- **THEN** the `triage` model decides the proposal

#### Scenario: Partial reply of intake
- **WHEN** `JevFake` omits one of the asked intake answers
- **THEN** `JevIntakeModel.propose` falls back to the `triage` model without raising `KeyError`

### Requirement: Shadow mode answers beside the triage model
With `shadow`, intake SHALL use the `triage` model for every label and flag, ask Jev the non-priority questions once after the `triage` reply is accepted, and change no label, flag, comment, or placement regardless of Jev's answers or errors.

#### Scenario: Jev differs on every field
- **WHEN** the setting is `shadow` and Jev answers another type, Value, Effort and a flag
- **THEN** the decision shows the type, priority, Value, Effort and possible duplicate of the `triage` model

#### Scenario: Jev fails in shadow
- **WHEN** the setting is `shadow` and the gateway answers a Jev request with status 503
- **THEN** the candidate is placed as with `off`, the issue gets no shadow mark, and the decision record of the candidate has the resolver `fallback`

#### Scenario: A triage reply is unusable
- **WHEN** the setting is `shadow` and the `triage` model gives no usable reply
- **THEN** intake sends no Jev request for the candidate

#### Scenario: A candidate holds a secret
- **WHEN** the setting is `shadow` and the body of a new candidate holds a token that the secret scan finds
- **THEN** intake raises a security error and sends no `triage` request and no Jev request

## REMOVED Requirements

### Requirement: Shadow mode counts the agreement of Jev
**Reason**: Intake sends no count of the agreement for each field. The mark `intake.jev_shadow` holds the two answers of each field, and the report compares them.
**Migration**: `devops roadmap eval jev --from-shadow` prints for each field how often the two answers agree. The requirement "Shadow mode writes one decision record for each candidate" states what intake counts.

### Requirement: One counter for the Jev fields of both modes
**Reason**: Intake does not send the counter `devops_cli_roadmap_intake_jev_fields_total`. Mode `shadow` counts one decision for each candidate in the counter that all decision points share.
**Migration**: The requirement "Shadow mode writes one decision record for each candidate" names the counter and its labels. The requirement "One bounded metric counts the decisions" of `decision-workflows` holds the limit of its series.
