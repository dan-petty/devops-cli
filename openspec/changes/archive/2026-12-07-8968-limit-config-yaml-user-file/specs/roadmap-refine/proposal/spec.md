## MODIFIED Requirements

### Requirement: Pre-build person questions still wait
`validate_proposal` MUST keep a `person` question open when its answer changes the pre-build plan, including a secret value, hardware or an edit of the devops-cli user configuration file `config.yaml`, also when the question mentions merging.

#### Scenario: Pre-build person questions hold the item
- **WHEN** a proposal asks "Which value does the owner type for the deploy key?", "Which config.yaml setting enables the merge?", and "Which disk does the owner put in the node before the deploy?" as `person` questions
- **THEN** all three stay in `open_questions`, `check_ready` returns false, and `next_step_of` returns `person`
