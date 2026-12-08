# Spec Delta

## ADDED Requirements

### Requirement: The onboard row edits no issue that quotes its marker
The `onboard` row SHALL take as its issue only an open issue whose body starts, after the leading whitespace, with `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`. It SHALL NOT edit, comment on or close an issue whose body holds the marker after other text.

#### Scenario: A clean round leaves a quoting issue alone
- **WHEN** the only open issue of the repository quotes the marker after other text, and the round finds no actionable row and no person step
- **THEN** the fake records no write, the result holds `issue_number` `None` and `issue_action` `none`, and the issue keeps its body and stays open
