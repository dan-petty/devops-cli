# Spec Delta

## MODIFIED Requirements

### Requirement: Claim refusal text names the agent path
The message `claim_held` SHALL name the agent and the person as the actors that may take an item from the Service.

#### Scenario: A person holds the item and an agent claims it
- **WHEN** The item holds `owner/human` and an agent runs `devops roadmap claim 42 --as agent --confirm`
- **THEN** the command exits 1, and the refusal message names the agent and the person
