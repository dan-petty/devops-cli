## MODIFIED Requirements

### Requirement: A Service log line names the repository of its work
Each JSON line and each exported log record that the roadmap Service writes while a repository reference is current SHALL carry `repo` with the casefolded `owner/name` of that reference. The router's delivery line, and the work of a sweep or of a metrics run on one repository, SHALL have a current reference. `RepoContextFilter` SHALL leave a record unchanged when no reference is current.

#### Scenario: A router delivery record names its repository
- **WHEN** the router handles a signed delivery for `Example-Org/Repo1` and writes its one record through `_Delivery.conclude` in `src/devops_cli/server/routes/webhooks.py` inside the scope of that repository
- **THEN** the JSON line holds `repo` with the value `example-org/repo1`

#### Scenario: A sweep names its repository
- **WHEN** a row of `devops roadmap sweep` for `Example-Org/App` writes one line and fails
- **THEN** the JSON line of the row and the exported record of the failure hold `repo` with the value `example-org/app`

#### Scenario: A metrics run names its repository
- **WHEN** `devops roadmap metrics` fails for `Example-Org/App`
- **THEN** the exported record of the failure holds `repo` with the value `example-org/app`

#### Scenario: A record with no current repository
- **WHEN** a Service logger writes a record that carries no `repo` of its own, with no current reference, through `RepoContextFilter` of `src/devops_cli/telemetry/repo_context.py`
- **THEN** the JSON line has no `repo` key
