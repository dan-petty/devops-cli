# Spec Delta

## REMOVED Requirements

### Requirement: Single canonical pull request life cycle document
**Reason**: The requirement states sentences, links and a line length of documents, and words that must stay absent. No program reads the sentences.
**Migration**: The hook `rumdl-check` finds a link to a heading that does not exist. `tests/invariants/test_skills.py` compares the copies of the skill `devops-pr-ci`.
