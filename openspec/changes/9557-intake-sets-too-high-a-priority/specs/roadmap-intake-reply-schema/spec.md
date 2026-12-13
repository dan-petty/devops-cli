# Spec Delta

## ADDED Requirements

### Requirement: The proposal schema lists the urgency facts

The reply schema that intake sends for a proposal SHALL hold `priority_facts`, a required list of objects. Each object SHALL hold `criterion`, one of the written P0 or P1 keys as an `enum`, and `quote`, a string. An empty list SHALL be valid.

#### Scenario: A request with the fact list

- **WHEN** intake asks for a proposal
- **THEN** the schema requires `priority_facts`, and its `criterion` is an enum of the written P0 and P1 keys

#### Scenario: A reply with no fact

- **WHEN** a reply holds an empty `priority_facts`
- **THEN** the schema accepts the reply

#### Scenario: A reply with an unknown criterion

- **WHEN** a reply holds a `criterion` that is not one of the written keys
- **THEN** the schema refuses the reply
