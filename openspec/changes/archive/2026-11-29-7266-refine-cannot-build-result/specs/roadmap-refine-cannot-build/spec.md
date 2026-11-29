# roadmap-refine-cannot-build Specification

## Purpose
Ensure refine honors open `(a person decides)` questions before empty `acceptance_criteria` checks, handles typed `cannot_build` replies cleanly, and records diagnostic `stop_reason` and `acceptance_criteria` counts on failed form checks.

## ADDED Requirements

### Requirement: Person question precedes missing criterion
Refine SHALL record an open `(a person decides)` question as a person wait even when the proposal has an empty `acceptance_criteria` list.

#### Scenario: Open person question with no criterion
- **WHEN** a scripted model returns a proposal that fits one pull request with an empty `acceptance_criteria` list and a key question marked `(a person decides)`
- **THEN** the refine round posts the question comment and records no `form_check` failure and no retry

### Requirement: Cannot-build result
Refine SHALL accept a reply that states the item cannot be built as written, with a reason and evidence, and SHALL write no proposal for that reply.

#### Scenario: Cannot-build reply
- **WHEN** a scripted model returns the cannot-build result with a reason and evidence instead of a proposal
- **THEN** refine posts one comment with the reason and evidence, records a person next step, and writes no proposal to the issue

### Requirement: No retry until the body changes
Refine SHALL not retry a cannot-build result until the issue body changes.

#### Scenario: Same body after cannot-build
- **WHEN** the refine job runs again on the same issue body after a cannot-build result
- **THEN** it makes no model call and posts no second comment

### Requirement: Cannot-build result line
The result line of a cannot-build round MUST name the cannot-build result and MUST NOT name the class `form_check`.

#### Scenario: Result line of cannot-build round
- **WHEN** a refine round ends with the cannot-build result
- **THEN** the result line names `cannot_build` and holds no `class=form_check` and no `failed_1=acceptance_criteria`

### Requirement: Failed form-check record
A failed `acceptance_criteria` form check SHALL record the stop reason and the criterion count in its result line.

#### Scenario: Failed form-check with no saved reply
- **WHEN** a refine round fails the form check on `acceptance_criteria`
- **THEN** the result line names `stop_reason` and the count of `acceptance_criteria`
