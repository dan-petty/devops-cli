# Spec Delta

## ADDED Requirements

### Requirement: The confirm run gets a claim as the statement that it does not hold
A claim of the search or of the premise run says what must be true for the plan to be right. The phase SHALL give each such claim to the confirm run with the words `This does not hold:` before it, so the answer `false` means that the claim is right.

#### Scenario: A claim of the search
- **WHEN** the search gives one blocking claim that does not hold
- **THEN** the request of the confirm run holds `This does not hold:` and the text of the claim after it
