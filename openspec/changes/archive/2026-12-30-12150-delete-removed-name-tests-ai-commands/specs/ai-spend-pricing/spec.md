# Spec Delta

## MODIFIED Requirements

### Requirement: A Jev decision call is recorded in the spend ledger
Each Jev decision call SHALL add one row to the spend ledger with the model `typesafe/jev-1.14`, the prompt and output tokens of the answer, and the cost of those tokens at the Jev price of 0.042 USD per million input tokens with no output charge. The call SHALL record the row after it gets the answer.

#### Scenario: One call through the Jev fake
- **WHEN** one decision call runs against `JevFake`, which answers 64 input tokens
- **THEN** the ledger holds one row for `typesafe/jev-1.14` with 64 prompt tokens and a cost that is the price of those tokens

#### Scenario: A cost report after one call
- **WHEN** one Jev call is recorded and `devops ai cost report --by model` runs
- **THEN** the report lists `typesafe/jev-1.14` with a non-zero token count
