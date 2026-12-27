## MODIFIED Requirements

### Requirement: A Service metric names its repository by the casefolded key
The `repo` label of each metric that a devops-cli process exports SHALL be the casefolded `RepoRef` key of the repository. For a `devops_cli_service_*` metric of the webhook router it SHALL be `other` for a repository that `service.repos` does not hold. `ServiceManager` SHALL hold `service.repos` as casefolded keys, and a PromQL query of a project review SHALL select a repository by the casefolded key, so that no metric and no query of a metric has the GitHub spelling of a repository.

#### Scenario: A configured repository keeps one label value
- **WHEN** a `ServiceManager` starts in `src/devops_cli/server/service.py` with `service.repos` holding `Example-Org/Repo1`
- **THEN** the primed `repo` labels hold `example-org/repo1` and no `Example-Org/Repo1`

#### Scenario: A metric for a repository outside service.repos
- **WHEN** the webhook router counts a delivery for a repository that `service.repos` does not hold, with the value of `RepoRef.metric_value` in `src/devops_cli/github/repo_ref.py`
- **THEN** its `repo` label is `other`

#### Scenario: Each metric of a sweep has the casefolded name
- **WHEN** `devops roadmap sweep` runs one good and one failing row for `service.repos` holding `Example-Org/App`
- **THEN** each exported metric with a `repo` label, among them `devops_cli_service_jobs_total` and `devops_cli_roadmap_step_seconds`, has `example-org/app` and no other value

#### Scenario: A project review reads the metrics of a repository with capitals
- **WHEN** `read_catalog` in `src/devops_cli/roadmap/project_review/dispatch.py` reads a Prometheus fact and a Loki fact for `Example-Org/App`
- **THEN** the PromQL query has `repo="example-org/app"`, and the LogQL query keeps `repo=Example-Org/App`, the text of the result line
