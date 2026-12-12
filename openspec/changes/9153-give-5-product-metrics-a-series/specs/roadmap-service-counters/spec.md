# Spec Delta

## ADDED Requirements

### Requirement: The Service starts the identity refusal counter at zero
The Service SHALL create the child of `devops_cli_service_identity_refused_total` at zero for the identity of its configured GitHub App when it starts.

#### Scenario: The identity refusal counter exists at zero after start
- **WHEN** the Service starts with the App identity `bot-account[bot]`
- **THEN** `devops_cli_service_identity_refused_total` exists at 0 with the label `identity="bot-account[bot]"`
