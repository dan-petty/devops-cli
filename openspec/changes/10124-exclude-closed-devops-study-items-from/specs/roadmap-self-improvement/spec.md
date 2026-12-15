## ADDED Requirements

### Requirement: Open owner decisions include only open devops-study items
The project review SHALL include `devops-study` rows in `owner_decisions` only for issues in the listing snapshot whose state is `open` and that are not pull requests.

#### Scenario: Closed issues with devops-study lines are excluded from owner decisions
- **WHEN** `evaluate_self_improvement` runs on a `ListingSnapshot` containing one open issue with a `devops-study` line, one closed issue with a `devops-study` line, and one open pull request with a `devops-study` line
- **THEN** `owner_decisions` contains the `devops-study` row only for the open issue and omits the closed issue and the pull request
