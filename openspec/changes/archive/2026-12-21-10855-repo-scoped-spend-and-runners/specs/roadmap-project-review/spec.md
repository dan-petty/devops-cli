## REMOVED Requirements

### Requirement: The dispatcher fills the placeholders of the window
**Reason**: The placeholders `{owner_label}` and `{repo_label}` replace `{name_slug}` (#10855), so the scenario of the name slug is no longer true. The requirement "The dispatcher fills the placeholders of the window and the repository labels" replaces it.
**Migration**: A fact query selects the Jobs or pods of the repository with `{owner_label}` and `{repo_label}` in a join on `kube_job_labels` or `kube_pod_labels`.

## MODIFIED Requirements

### Requirement: The catalog refuses unknown references and placeholders
The loader SHALL refuse a section that the catalog does not list, two facts with one id, a disagreement that names an unknown fact, and a placeholder other than `{start}`, `{end}`, `{range}`, `{base}`, `{head}`, `{repo}`, `{owner_label}`, `{repo_label}` and `{namespaces}`. A refusal SHALL raise `RoadmapReviewError` with a message that names the fact.

#### Scenario: A section that the catalog does not list is refused
- **WHEN** the fact `prometheus.example` names the section `unknown`, and `sections` does not list it
- **THEN** the loader raises `RoadmapReviewError`, and the message names `prometheus.example` and `unknown`

#### Scenario: An unknown placeholder is refused
- **WHEN** the query of the fact `github.example` holds `{owner}`
- **THEN** the loader raises `RoadmapReviewError`, and the message names `github.example` and the field `query`

#### Scenario: The removed name slug placeholder is refused
- **WHEN** the query of the fact `prometheus.example` holds `{name_slug}`
- **THEN** the loader raises `RoadmapReviewError`, and the message names `prometheus.example` and the field `query`

### Requirement: The runner Job count reads the Jobs that start in the window
The shipped fact `prometheus.runner_jobs_started` SHALL count the implement Jobs of the repository of the review whose start time is at or after the window start. It SHALL select the Jobs of the repository by their Job labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` in `kube_job_labels`. It SHALL NOT count a Job that started before the window, also when kube-state-metrics keeps the series of that Job in the window.

#### Scenario: A Job that started before the window and a Job that started in it
- **WHEN** promtool evaluates the query of the shipped `prometheus.runner_jobs_started`, filled for `example/project` and the window from `1970-01-01T01:00:00Z` to `1970-01-01T02:00:00Z`, over fixture series of `kube_job_status_start_time` and `kube_job_labels` of an implement Job of `example/project` that started before the window and has a series in it, an implement Job of `example/project` that started in the window, and an implement Job of `other/project` that started in the window
- **THEN** the value is 1

#### Scenario: Only a Job that started before the window
- **WHEN** the fixture series hold only the implement Job of `example/project` that started before the window
- **THEN** the query gives no series

## ADDED Requirements

### Requirement: The dispatcher fills the placeholders of the window and the repository labels
Before it sends a query, the dispatcher SHALL replace each placeholder: `{start}` and `{end}` with the UTC window times, `{range}` with the window length in seconds and `s`, `{base}` and `{head}` with the commits, `{repo}` with `owner/name`, `{owner_label}` and `{repo_label}` with the `RepoRef` label values, and `{namespaces}` with the review namespaces joined with `|`. It SHALL keep every other brace.

#### Scenario: The placeholders of a PromQL query
- **WHEN** the window is the 7 days to `2026-11-11T14:51:23Z` of `example/project`, and a fact query is `sum(increase(devops_cli_service_jobs_total{repo="{repo}"}[{range}]))`
- **THEN** the sent query is `sum(increase(devops_cli_service_jobs_total{repo="example/project"}[604800s]))`

#### Scenario: The label values of a Job label query
- **WHEN** the repository is `Example/My.Project`, and a fact query is `kube_job_labels{label_roadmap_devops_cli_owner="{owner_label}", label_roadmap_devops_cli_repo="{repo_label}"}`
- **THEN** the sent query is `kube_job_labels{label_roadmap_devops_cli_owner="example", label_roadmap_devops_cli_repo="my.project"}`

#### Scenario: The project namespaces of a workload query
- **WHEN** `roadmap.project_review.namespaces` is `devops` and `llm`, and the query of a `rows` fact is `max by (namespace, pod) (redis_memory_max_bytes{namespace=~"{namespaces}"} == 0)`
- **THEN** the dispatcher sends `max by (namespace, pod) (redis_memory_max_bytes{namespace=~"devops|llm"} == 0)` to the fixture Prometheus
