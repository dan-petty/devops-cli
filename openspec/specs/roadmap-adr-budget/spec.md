# roadmap-adr-budget Specification

## Purpose

Maintains the ADR prompt token cap with at least `1000` tokens of headroom above all ADRs in force in `docs/adr/` and matching comment counts in `src/devops_cli/config/constants.py`.

## Requirements

### Requirement: ADR budget headroom
`CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` SHALL exceed the token count of all ADRs in force in `docs/adr/` by at least `1000` tokens while staying at or below an eighth of `DEFAULT_AI_IMPLEMENT_CONTEXT_WINDOW`. A guard helper SHALL fail and name every dropped ADR when remaining headroom is under `1000` tokens.

#### Scenario: Live ADRs leave at least 1,000 tokens of headroom
- **WHEN** the guard test reads all ADRs in force from `docs/adr/` and counts their `entry` tokens with `count_tokens`
- **THEN** `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` exceeds that total by at least `1000` tokens

#### Scenario: Guard helper fails on low headroom
- **WHEN** the guard helper is called with ADR entries that leave `900` tokens under `cap`
- **THEN** the helper fails with a message naming the ADR that `fit_to_budget` leaves out

### Requirement: ADR budget comment parity
The comment of `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` in `src/devops_cli/config/constants.py` SHALL state the number of ADRs in force, their measured token count, and the `1000`-token margin rule.

#### Scenario: Constant comment matches docs/adr
- **WHEN** the guard test parses the comment above `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`
- **THEN** the stated ADR count and token total match the live `docs/adr/` measurement
