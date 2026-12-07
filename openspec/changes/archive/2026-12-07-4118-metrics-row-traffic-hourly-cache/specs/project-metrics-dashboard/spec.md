# Spec Delta

## ADDED Requirements

### Requirement: The repository and its traffic are read once an hour
`get_repository_traffic_metrics` SHALL read `repos/<repo>` and the four traffic endpoints of a repository at most once in each hour of a process, and a call inside that hour SHALL give the values of the last read. A read in which a request failed with a failure that is not a refusal by the token MUST NOT be held. The report SHALL carry the id that GitHub gives the repository, or 0 when the read of the repository gave no answer.

#### Scenario: Two rounds of one repository in one hour
- **WHEN** `uv run pytest tests/github/test_github_metrics.py` runs 2 rounds of `get_repository_traffic_metrics` for the same repository within 1 hour
- **THEN** the test counts 1 read of `repos/<repo>` and 1 read of each traffic endpoint, and the second report equals the first

#### Scenario: A round after the hour
- **WHEN** a round runs more than 1 hour after the first
- **THEN** the repository and the four traffic endpoints are read again

#### Scenario: A failed read of the repository
- **WHEN** the read of `repos/<repo>` fails
- **THEN** the report has `repo_id` 0 and the next round reads the repository again
