# adr-conflict-decision-point Specification

## Purpose

The decision point `alternatives.adr_conflict_asked` asks in shadow mode whether an item asks for the rejected option of an ADR.

## Requirements

### Requirement: The point runs in shadow mode
The registry SHALL hold the decision point `alternatives.adr_conflict_asked` in the mode `shadow` by default, and the alternatives check SHALL ask it about each ADR conflict that the ADR and the item confirm. In a phased check, the `agent` phase SHALL ask it, because only that container holds the model key, and the `publish` phase SHALL ask no decision model. The answer SHALL write the decision record and the count and SHALL change no conflict record.

#### Scenario: A confirmed conflict
- **WHEN** the check confirms an ADR conflict
- **THEN** the point gets the ADR title, the option, the quote and the item title, and the conflict is recorded whatever the band

#### Scenario: A phased check
- **WHEN** the phases `prepare`, `agent` and `publish` check an item whose reply holds a confirmed ADR conflict
- **THEN** the phase `agent` sends one request to the decision model, the other phases send none, and `agent` is the one container of WorkflowTemplate `roadmap-alternatives` with `DEVOPS_CLI_AI_API_KEY`
