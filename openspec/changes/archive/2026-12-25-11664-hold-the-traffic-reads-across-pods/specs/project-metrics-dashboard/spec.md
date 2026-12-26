## MODIFIED Requirements

### Requirement: The repository and its traffic are read once an hour
`get_repository_traffic_metrics` SHALL read `repos/<repo>` and the four traffic endpoints of a repository at most once in each hour of a process, and a call inside that hour SHALL give the values of the last read. The processes that send the ACL user `sweep` SHALL share that read through `valkey-devops`. A read with a failure that is not a refusal by the token MUST NOT be held. The report SHALL carry the GitHub id of the repository, or 0 when that read gave no answer.

#### Scenario: Two rounds of one repository in one hour
- **WHEN** `uv run pytest tests/github/test_github_metrics.py` runs 2 rounds of `get_repository_traffic_metrics` for the same repository within 1 hour
- **THEN** the test counts 1 read of `repos/<repo>` and 1 read of each traffic endpoint, and the second report equals the first

#### Scenario: Two pods in one hour
- **WHEN** two processes that send the ACL user `sweep` each run `devops roadmap metrics` within 1 hour
- **THEN** the second sends no request for the repository or its traffic, and sends the same gauge values

#### Scenario: The shared cache does not answer
- **WHEN** `devops roadmap metrics` runs while `valkey-devops` does not answer
- **THEN** the round reads the repository and its traffic from GitHub and sends the gauges

#### Scenario: Another ACL user
- **WHEN** a process that does not send the ACL user `sweep` reads the traffic
- **THEN** it holds the read in its memory and sends no traffic key to `valkey-devops`

#### Scenario: A round after the hour
- **WHEN** a round runs more than 1 hour after the first
- **THEN** the repository and the four traffic endpoints are read again

#### Scenario: A failed read of the repository
- **WHEN** the read of `repos/<repo>` fails
- **THEN** the report has `repo_id` 0 and the next round reads the repository again
