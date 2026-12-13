# Spec Delta

## MODIFIED Requirements

### Requirement: The reason comment holds only the facts that the labels do not show

The intake reason comment SHALL give only a scope with no declared label, the reason of a Priority other than P2-Medium, of a P0 decision on evidence, of a checked or refused urgency fact, or of a cap, the possible original and the related item. It SHALL not state the type, scope, Value, Effort or milestone again. With no such fact, intake SHALL post no reason comment.

#### Scenario: The usual fields and no related item

- **WHEN** the model proposes P2-Medium, cites no evidence, names no urgency fact and names no possible original or related item
- **THEN** intake sets the labels and posts no reason comment

#### Scenario: A related item

- **WHEN** the model names a related item and proposes P2-Medium
- **THEN** the reason comment holds one line, which links the related item and gives its reason

#### Scenario: A Priority other than P2-Medium

- **WHEN** the model proposes P1-High with a checked P1 fact, and the type, Value and Effort
- **THEN** the reason comment holds the Priority and its reason, and no line for the type, Value or Effort

#### Scenario: A P2 with a refused fact

- **WHEN** the model proposes P1-High with a P1 fact that intake refuses, no other fact passes, and intake sets P2-Medium
- **THEN** the reason comment holds the Priority line with the refusal reason

### Requirement: The Priority line drops the label value

The Priority line of the reason comment SHALL name each checked urgency fact that set P0 or P1 and each refused fact with its refusal reason. With a fact, it SHALL drop the model's priority reason. With no fact, it SHALL keep that reason and any P0 granted or refused text. It MUST NOT copy the `priority/*` label value (`P0-Critical`, `P1-High`, `P2-Medium`, `P3-Low`). It SHALL show `an issue` in place of each `#N` that the candidate body holds, in a quote or a refusal reason.

#### Scenario: P1 priority omits label value

- **WHEN** intake plans an issue with a checked P1 fact and reason `users wait.`
- **THEN** the posted comment line names the P1 quote, holds no `P1-High` and does not hold `users wait.`

#### Scenario: P0 grant keeps reason and shows one P0

- **WHEN** intake grants P0 from confirmed evidence with a priority reason and the proposal names no fact
- **THEN** the Priority line keeps the reason and granted text and contains `P0` once

#### Scenario: A blocker quote holds an issue number of the body

- **WHEN** a blocker fact quotes `This item blocks #5161.`, the body holds #5161, and #5161 holds a lower priority
- **THEN** the Priority line shows `an issue` in place of `#5161`, the refusal reason names the criterion and no issue number, and no non-duplicate line of the comment holds an `#N` of the body

#### Scenario: A refused P0 fact with a passing P1 fact

- **WHEN** a proposal has a refused P0 fact and a passing P1 fact
- **THEN** the Priority line names the P1 quote and the refusal reason, drops the model's priority reason, and does not call the refused fact a CI failure, also when that reason says `which is a CI failure`
