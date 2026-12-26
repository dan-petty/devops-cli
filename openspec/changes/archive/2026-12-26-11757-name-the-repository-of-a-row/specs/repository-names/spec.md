## MODIFIED Requirements

### Requirement: A round span names its repository with the VCS attributes
Each `service.row`, `service.step` and `service.item` span of a round SHALL carry `vcs.provider.name`, `vcs.owner.name` and `vcs.repository.name` from the reference of its repository, and SHALL NOT carry `service.repo`.

#### Scenario: A round span names its repository
- **WHEN** `devops roadmap sweep` runs one due row for `Example-Org/App`, and the row works on one item
- **THEN** the span of each step, of the row and of the item holds `vcs.provider.name=github`, `vcs.owner.name=example-org` and `vcs.repository.name=app`, and no `service.repo` attribute

### Requirement: A Service metric names its repository by the casefolded key
The `repo` label of a `devops_cli_service_*` metric SHALL be the casefolded `RepoRef` key of the repository, or `other` for a repository that `service.repos` does not hold; `ServiceManager` SHALL hold `service.repos` as casefolded keys, so no metric of the Service carries the GitHub spelling of a repository.

#### Scenario: A configured repository keeps one label value
- **WHEN** a `ServiceManager` starts in `src/devops_cli/server/service.py` with `service.repos` holding `Example-Org/Repo1`
- **THEN** the primed `repo` labels hold `example-org/repo1` and no `Example-Org/Repo1`

#### Scenario: A metric for a repository outside service.repos
- **WHEN** the webhook router counts a delivery for a repository that `service.repos` does not hold, with the value of `RepoRef.metric_value` in `src/devops_cli/github/repo_ref.py`
- **THEN** its `repo` label is `other`
