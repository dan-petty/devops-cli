# roadmap-intake-reply-schema Specification

## Purpose
The reply schema that `devops roadmap intake` sends with each proposal request, so that the structured output of the model keeps each field that has a fixed list of values to that list.

## Requirements

### Requirement: The proposal schema lists the values of each fixed field
The reply schema that intake sends for a proposal SHALL make `type` required and one of the request's `types`, `priority` one of `P0-Critical`, `P1-High`, `P2-Medium` and `P3-Low`, and `value` and `effort` each one of `High`, `Medium` and `Low`, each list as an `enum`. When the request has no `types`, `type` SHALL stay free text.

#### Scenario: A request with types
- **WHEN** intake asks for a proposal with the types `type/bug` and `type/feature`
- **THEN** the schema it sends requires `type`, `priority`, `value` and `effort`, with the enums `["type/bug", "type/feature"]`, `["P0-Critical", "P1-High", "P2-Medium", "P3-Low"]`, `["High", "Medium", "Low"]` and `["High", "Medium", "Low"]`

#### Scenario: A reply with an empty type
- **WHEN** a reply to a request with types has an empty `type`
- **THEN** the schema of the request refuses the reply

#### Scenario: A request with no types
- **WHEN** intake asks for a proposal with no types
- **THEN** the schema it sends has `type` as a string with no enum

### Requirement: Intake asks the model once for each candidate
Intake SHALL send one proposal request for each candidate. When the proposal names a value that is not on its list, intake SHALL skip the candidate, write nothing for it, and name the problem in its report.

#### Scenario: A proposal with a type off the list
- **WHEN** the model proposes the type `type/perf`, which is not one of the repository's types
- **THEN** intake sent one proposal request, skips the candidate with "type 'type/perf' is not one of" in its reason and report, and places no item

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
