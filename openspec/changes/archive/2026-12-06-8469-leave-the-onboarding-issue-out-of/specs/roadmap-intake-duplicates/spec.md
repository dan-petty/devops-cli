## MODIFIED Requirements

### Requirement: Fixed-before candidates
Intake SHALL add the issues closed as completed and the pull requests merged in the last 90 days to the candidates of the duplicate search, with the same embeddings as the items. It SHALL add no issue whose body starts, after the leading whitespace, with `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`: the onboarding issue of the Service is a status record, no fix and no work item.

#### Scenario: The window is 90 days
- **WHEN** a pull request merged 89 days ago, a pull request merged 91 days ago, an issue closed as completed 89 days ago and one 91 days ago exist, and intake runs
- **THEN** the shortlist holds the first and the third and holds neither of the others

#### Scenario: A closed onboarding issue
- **WHEN** the onboarding issue of the Service, whose body starts with `<!-- devops roadmap onboard -->`, is closed as completed in the last 90 days, and intake runs over a candidate whose title is close to it
- **THEN** the shortlist holds no such issue, and the candidate holds no possible original and no flag from it
