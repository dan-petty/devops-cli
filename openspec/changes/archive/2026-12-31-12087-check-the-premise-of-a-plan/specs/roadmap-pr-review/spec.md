# Spec Delta

## ADDED Requirements

### Requirement: The confirm run gets a claim as the statement that it does not hold
The phase SHALL give each claim of the search or of the premise run to the confirm run with the words `This does not hold:` before it. A claim says what must be true for the plan to be right, but the search also writes claims that name the defect. The prompt of the confirm run SHALL tell it to judge the effect of such a claim.

#### Scenario: A claim of the search
- **WHEN** the search gives one blocking claim that does not hold
- **THEN** the request of the confirm run holds `This does not hold:` and the text of the claim after it
