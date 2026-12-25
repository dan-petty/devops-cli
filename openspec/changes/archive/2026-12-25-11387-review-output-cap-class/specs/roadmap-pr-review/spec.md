## ADDED Requirements

### Requirement: A failed model call writes the class of its error
The result line of a review whose model call failed SHALL hold the class that `failure_class_of` gives for the error of the call. The `agent` phase SHALL write that class in the field `failure_class` of the verdict file, and the `publish` phase SHALL write it in the result line. A verdict file with no class SHALL give `provider`.

#### Scenario: The output token limit cuts the reply in the run in one step
- **WHEN** the judge raises `OutputTokenLimitError` in `run_review`
- **THEN** the result line holds `class=output_cap infra=false`

#### Scenario: The output token limit cuts the reply in the run in phases
- **WHEN** the judge raises `OutputTokenLimitError` in the `agent` phase, and the `publish` phase reads the verdict file
- **THEN** the result line holds `class=output_cap infra=false`

#### Scenario: Another model call fails
- **WHEN** the judge raises `AIKeySpendLimitError` or `AIClientError`, in the run in one step or in phases
- **THEN** the result line holds `class=spend_limit infra=true` or `class=provider infra=true`

#### Scenario: A verdict file with no class
- **WHEN** the `publish` phase reads a verdict file with the status `failed` and no `failure_class`
- **THEN** the result line holds `class=provider infra=true`

## MODIFIED Requirements

### Requirement: A run with read tools that fails gives no verdict
A search or a confirm run that ends with an error SHALL give a failed review with the class that `failure_class_of` gives for the error, and never mergeable. The same result SHALL come when the clone does not hold the judged head. A run that stops at its budget has the status `limit_reached`.

#### Scenario: A run ends with an error
- **WHEN** the gateway gives an error to the search or to the confirm run of a plan
- **THEN** the verdict file holds the status `failed` and no reply, and the step writes no review and no label

#### Scenario: The clone does not hold the head
- **WHEN** git cannot read the judged head in the clone of a plan
- **THEN** the phase sends no search and the review fails
