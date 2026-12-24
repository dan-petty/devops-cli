## ADDED Requirements

### Requirement: A reviewer quotes code with single quotes
The system prompt of each of the two reviewers SHALL tell the model to write no double quote inside a text of the reply, and to write a single quote in its place. A double quote ends the text of a JSON reply, so the fix agent would get half of a finding.

#### Scenario: The prompts hold the rule
- **WHEN** `tests/roadmap/steps/test_roadmap_step_review_judge.py` loads `roadmap_review_pull.md` and `roadmap_review_defects.md`
- **THEN** each prompt says `Do not write a double quote inside a text of the reply`
