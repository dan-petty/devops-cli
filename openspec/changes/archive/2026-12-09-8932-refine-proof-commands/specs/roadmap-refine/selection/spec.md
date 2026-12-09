## ADDED Requirements

### Requirement: A Ready item with an old section that names a deleted command gets one new round

A Ready item whose recorded `refine.rules` is older than `CONST_ROADMAP_REFINE_RULES_SINCE`, or absent, and whose refine section names a `devops` command that the command tree does not take, SHALL be due for a round. The round SHALL record the current rules version, so the item gets no second round for the same section.

#### Scenario: One new round

- **WHEN** `_refinable` reads a Ready item with an old rules version and a section that names `uv run devops ci --check --only k8s`
- **THEN** it returns the item, and it returns no item for the same section with the current rules version, or for a section whose command runs
