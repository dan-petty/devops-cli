# Spec Delta

## ADDED Requirements

### Requirement: The step keeps a verdict label changed after the read
With `--confirm` in the mode `on`, when the verdict labels of the fresh read differ from those of the read at the start of the step, the step SHALL keep the labels that the pull request holds, write no label, call no `mark_ready` and no `mark_draft`, and SHALL still post its COMMENT reviews and write its record. Its report `label` and its reviews SHALL name the label that the pull request holds.

#### Scenario: A person changes the verdict label between prepare and publish
- **WHEN** a test seeds an open delivery draft with the label `verdict/mergeable`, runs `prepare_phase`, replaces the label with `verdict/fix-implementation`, runs `agent_phase` with a Mergeable reply and then `publish_phase` with `confirm=True`
- **THEN** the pull request keeps `verdict/fix-implementation`, the step posts its reviews and writes its review record, it calls no `mark_ready` and no `mark_draft`, and the report `label` names `verdict/fix-implementation`

#### Scenario: The verdict label did not change
- **WHEN** a test runs `prepare_phase`, `agent_phase` with a Mergeable reply and `publish_phase` with `confirm=True` with no label change
- **THEN** the report says mergeable with the label `verdict/mergeable`, the pull request holds `verdict/mergeable`, and `mark_ready` is called one time

#### Scenario: The pull request holds no verdict label after the change
- **WHEN** the verdict labels of the fresh read are empty and the labels of the read at the start of the step hold a verdict label
- **THEN** the step writes no label, and the report `label` is empty
