## ADDED Requirements

### Requirement: Optional repository on ServiceSpec
`ServiceSpec` SHALL take the optional field `repo`, a lower-case name of a repository. With `repo`, the dashboard tags SHALL start with the repository and `slo`, and the dashboard SHALL have one link of the type `dashboards` with `tags` of the repository, shown as a dropdown, that keeps the time range and the variables. Without `repo`, the dashboard SHALL have neither.

#### Scenario: A spec with a repository
- **WHEN** `service_dashboard` builds a spec with `repo = "shop"`
- **THEN** the tags are `shop`, `slo`, `sre`, `service` and `generated`, and the dashboard has the one link `shop dashboards` by the tag `shop`

#### Scenario: A spec without a repository is unchanged
- **WHEN** `service_dashboard` builds a spec with no `repo`
- **THEN** the tags are `sre`, `service` and `generated`, and the dashboard has no link

#### Scenario: A repository that is no tag name
- **WHEN** a spec has `repo = "Shop"`
- **THEN** the spec is refused with an error that names `repo`
