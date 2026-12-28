# Spec Delta

## ADDED Requirements

### Requirement: A cannot-build reply refuses a stub reason or evidence
`CannotBuild` SHALL refuse a `reason` or `evidence` that `is_placeholder` takes as a placeholder, with the error type `placeholder_text`. A refused reply SHALL go back to the model once. A second stub reply SHALL be a placeholder failure of the item: refine SHALL write no record mark, no comment and no body, and the record SHALL keep its next step.

#### Scenario: A reply with a stub reason and evidence
- **WHEN** `CannotBuild` validates `reason` `Placeholder reason.`, `evidence` `Placeholder evidence.` and `agent_command` `["echo test"]`
- **THEN** validation fails with the type `placeholder_text`, and the refine record keeps its previous next step

#### Scenario: Two stub cannot-build replies in a round
- **WHEN** the model returns that cannot-build reply twice for one item
- **THEN** the plan holds one placeholder failure of the item, the model got 2 calls, the item gets no comment and no job record write, and its recorded next step stays as it was

#### Scenario: A reason that names the word in a sentence
- **WHEN** `CannotBuild` validates `reason` `The placeholder of the template stays in the body.` and a real `evidence`
- **THEN** validation passes
