## ADDED Requirements

### Requirement: Row 10 reports required check entry differences
When `required_status_checks` check `context` names match the live ruleset with no dropped checks but entries differ on sub-fields or contain duplicate live entries, row 10 SHALL emit concise entry change lines instead of dumping the full `rules` list.

#### Scenario: Required check entry differs on integration_id
- **WHEN** the live `required_status_checks` rule holds the same check `context` names as the desired rule without `integration_id` while the desired entry specifies `integration_id`
- **THEN** row 10 emits a concise change line naming the differing check `context` and `integration_id` instead of dumping the full `rules` list

#### Scenario: Live ruleset holds duplicate required check entries
- **WHEN** the live `required_status_checks` rule holds duplicate entries for a required check `context`
- **THEN** row 10 emits a concise change line naming duplicate entry removal for that `context` instead of dumping the full `rules` list
