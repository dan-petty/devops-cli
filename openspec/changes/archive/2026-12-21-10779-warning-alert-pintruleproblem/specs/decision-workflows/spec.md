## ADDED Requirements

### Requirement: The decision counter series exist when the Service starts
The Service SHALL send a zero sample of `devops_cli_decision_point_total` for each label set that the points of the registry can count, when the Service starts and before the process resolves a decision point. The label sets SHALL come only from the registry. A zero sample SHALL NOT change a count.

#### Scenario: The series exist before the first decision
- **WHEN** the Service starts and sends its metrics before any decision of the process
- **THEN** the counter holds one zero sample for each label set that the registry lists for each of its points, and each point has at least one label set with the resolver `fallback`

#### Scenario: The first decision adds to its primed series
- **WHEN** a point resolves with the `fallback` resolver after the Service has primed the counter
- **THEN** the label set of that point and the resolver `fallback` holds the zero sample first and the count 1 after, with the same labels

#### Scenario: A catalogue of one point primes only its label sets
- **WHEN** a test primes the counter from a registry that holds one point
- **THEN** the counter holds a zero sample for each label set of that point and no series for a point or a resolver that the registry does not hold

## MODIFIED Requirements

### Requirement: No decision model configured means today's behavior
With `ai.decision_model` empty, a point that has no rule SHALL send no request to any model, SHALL count no decision and SHALL leave the workflow as it is without the point. A point that has a rule SHALL still run the rule when its mode is `shadow` or `on`. The setting `ai.decision_model` SHALL accept only the name of a System One decision model.

#### Scenario: Empty model name
- **WHEN** `ai.decision_model` is empty and a workflow reaches a point with the mode `on`
- **THEN** the fake decision model gets no request, no counter changes, and the result of the workflow is the same as with the mode `off`

#### Scenario: A name that is not a decision model
- **WHEN** the settings load with `ai.decision_model` set to the name of a model that writes text
- **THEN** the load fails and the error names the setting

### Requirement: One bounded metric counts the decisions
The counter `devops_cli_decision_point_total` SHALL count the decisions with the labels `point`, `resolver` (`rule`, `model` or `fallback`), `band` (`continue`, `review`, `flag` or `none`) and `mode` (`shadow` or `on`). A point with the mode `off` SHALL count no decision. The documents SHALL state the series count of the catalogue.

#### Scenario: The labels are bounded
- **WHEN** a test runs every registered point in every mode with every resolver
- **THEN** the counter has at most 14 series for each point, 8 for a point with one resolver besides the fallback, and no label value is outside the sets above
