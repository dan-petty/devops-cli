# Spec Delta

## ADDED Requirements

### Requirement: A result line counts the fallbacks of its own candidate
Intake SHALL record in the result line of a candidate the number of Jev fallbacks of that candidate's own decision. It SHALL NOT record the total of the intake round.

#### Scenario: Two failed candidates in one round
- **WHEN** two candidates of one intake round each get HTTP 503 from Jev and the `triage` model decides their proposals
- **THEN** the result line of each candidate has `fallbacks=1`

#### Scenario: A failed write after a fallback
- **WHEN** Jev falls back to the `triage` model for a candidate and the write that places the candidate fails
- **THEN** the result line of that candidate has `fallbacks=1`

### Requirement: A candidate that Jev answers records no fallback
Intake SHALL record `fallbacks=0` and `first_pass=true` on the result line of a candidate that Jev answered, also when another candidate of the same round fell back to the `triage` model.

#### Scenario: Jev answers after a fallback
- **WHEN** a candidate of a round after a candidate with a Jev fallback receives a complete Jev answer
- **THEN** its result line has `fallbacks=0` and `first_pass=true`

### Requirement: The fallback count crosses a wrapper of the intake model
Intake SHALL record the fallback count of a candidate also when another object of the run wraps the intake model, such as the spend meter of a command.

#### Scenario: The command counts its spend
- **WHEN** the command `devops roadmap intake` wraps the Jev intake model in its spend meter and Jev answers a candidate with HTTP 503
- **THEN** the result line of that candidate has `fallbacks=1`

### Requirement: A missing fallback count is an error
Each intake model call SHALL publish the fallback count of the candidate it decides. Intake SHALL raise `RoadmapIntakeFallbackCountError` when a model returns a proposal for a candidate without a published fallback count, instead of recording `fallbacks=0`.

#### Scenario: No count from the model
- **WHEN** an intake model returns a proposal for a candidate without publishing a fallback count
- **THEN** intake raises `RoadmapIntakeFallbackCountError`
