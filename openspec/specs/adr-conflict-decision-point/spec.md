# adr-conflict-decision-point Specification

## Purpose

The decision point `alternatives.adr_conflict_asked` asks in shadow mode whether an item asks for the rejected option of an ADR.

## Requirements

### Requirement: The point runs in shadow mode
The registry SHALL hold the decision point `alternatives.adr_conflict_asked` in the mode `shadow` by default, and the alternatives check SHALL ask it about each confirmed ADR conflict. The answer SHALL write the decision record and the count and SHALL change no conflict record.

#### Scenario: A confirmed conflict
- **WHEN** the check confirms an ADR conflict
- **THEN** the point gets the ADR title, the option, the quote and the item title, and the conflict is recorded whatever the band
