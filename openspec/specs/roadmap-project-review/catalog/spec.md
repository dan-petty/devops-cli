# roadmap-project-review/catalog Specification

## Purpose
Validate the review catalog, render its queries, dispatch its facts and guard the rows that the review reads.

## Requirements

### Requirement: The catalog defines each fact and a JSON Schema validates it
The project review SHALL read the facts that are not git facts from `catalog.yaml`, and SHALL validate the catalog against its JSON Schema before any read. Each fact SHALL have an id, a reader kind, a section, a query template, a unit and a definition. A refusal SHALL raise `RoadmapReviewError` with a message that names the fact and the field.

#### Scenario: A fact with no id is refused
- **WHEN** a fixture catalog holds one fact with no `id` field and the loader reads it
- **THEN** the loader raises `RoadmapReviewError`, and the message names the index of the fact and the field `id`

#### Scenario: A fact with no section is refused
- **WHEN** a fixture catalog holds the fact `prometheus.example` with no `section` field
- **THEN** the loader raises `RoadmapReviewError`, and the message names `prometheus.example` and the field `section`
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
### Requirement: A Service metric query names its repository
The catalog schema SHALL refuse a `prometheus` fact whose query names a metric that starts with `devops_cli_service_` and holds no `{repo}` placeholder. The loader SHALL also refuse each selector of such a metric, in the query or in the `base` metric of a fact, whose own braces hold no matcher `repo="{repo}"`.

#### Scenario: A Service metric with no repository is refused
- **WHEN** the query of the `prometheus` fact `prometheus.stage_runs` is `sum(increase(devops_cli_service_jobs_total{row="stage"}[{range}]))`
- **THEN** the loader raises `RoadmapReviewError`, and the message names `prometheus.stage_runs`

#### Scenario: A ratio whose numerator has no repository is refused
- **WHEN** the query of the fact `prometheus.service_slo1` is `sum(increase(devops_cli_service_jobs_total{row="stage", result="success"}[{range}])) / sum(increase(devops_cli_service_jobs_total{repo="{repo}", row="stage"}[{range}]))`
- **THEN** the loader raises `RoadmapReviewError`, and the message names `prometheus.service_slo1` and `devops_cli_service_jobs_total`
### Requirement: A review query gives no host name
The catalog schema SHALL refuse a `prometheus` or `loki` fact whose query groups by `node` or `instance`.

#### Scenario: A query by node is refused
- **WHEN** the query of the fact `prometheus.memory_requests` is `sum by (node) (kube_pod_container_resource_requests{resource="memory"})`
- **THEN** the loader raises `RoadmapReviewError`, and the message names `prometheus.memory_requests`
### Requirement: A Service SLI is the value of one repository
A fact on a Service metric SHALL give the value of the repository of the review, and SHALL NOT add the values of the repositories together.

#### Scenario: Seven repositories
- **WHEN** a fixture Prometheus gives the SLO 1 of the Service 0.372 for `example/project` and 0.555 for each of six other repositories, and gives 0.927 for a query with no `repo` matcher
- **THEN** the fact `prometheus.service_slo1` of `example/project` has the value 0.372
### Requirement: Prometheus and Loki facts are read at the end of the window
The `prometheus` and `loki` readers SHALL send each query as an instant query with the `time` parameter set to the end of the window.

#### Scenario: A past window
- **WHEN** the review reads a `prometheus` fact and a `loki` fact for the window that ends at `2026-11-11T14:51:23Z`
- **THEN** each recorded request to `/api/v1/query` and to `/loki/api/v1/query` holds `time` with that instant
### Requirement: A source past its retention marks its facts expired
When the start of the window is more than 1 hour older than the retention limit of a reader kind, or of a fact, the dispatcher SHALL give each fact of it the status `expired`, a null value and a reason that names the retention, and SHALL send no request for it. The command SHALL give one time now to the window and to the retention test.

#### Scenario: A window that ended 40 days ago
- **WHEN** the window ended 40 days ago and the retention of the `prometheus` reader kind is `30d`
- **THEN** each `prometheus` fact has the status `expired`, the value null and a reason that is not empty, and the fake Prometheus records 0 requests

#### Scenario: A window as long as the retention
- **WHEN** the window is the 30 days to the whole minute before the time now, and the retention of the `prometheus` reader kind is `30d`
- **THEN** the `prometheus` fact has the status `ok` and the value of the fixture Prometheus
### Requirement: A missing value is never zero
The dispatcher SHALL give a fact the status `skipped` with a reason when a `requires` condition is false or when a query matches no series. It SHALL give a fact the status `error` with the first line of the error when its read raises a project error, and SHALL read the other facts. Each fact that is not `ok` SHALL have a null value.

#### Scenario: An unset address
- **WHEN** the setting `prometheus.url` has no value
- **THEN** each `prometheus` fact has the status `skipped`, a null value and a reason that names `prometheus.url`, and no request is sent

#### Scenario: A scalar query with no series
- **WHEN** a fixture Prometheus answers a `scalar` fact with an empty vector
- **THEN** the fact has the status `skipped`, a null value and a reason that says that no series matched

#### Scenario: A failed read
- **WHEN** the fixture Loki answers HTTP 500 to each attempt, and the catalog also holds a `prometheus` fact
- **THEN** the `loki` fact has the status `error` and a reason, and the `prometheus` fact has the status `ok`

#### Scenario: A Loki address that answers a web page
- **WHEN** the fixture Loki answers HTTP 200 with `text/html`, and the catalog also holds a `prometheus` fact
- **THEN** the `loki` fact has the status `error` and a reason that names `loki.url`, and the `prometheus` fact has the status `ok`

#### Scenario: A rows query with no series
- **WHEN** a fixture Prometheus answers a `rows` fact with no `base` metric with an empty vector
- **THEN** the fact has the status `skipped`, a null value and a reason that says that no series matched
### Requirement: An empty answer is none only when its base metric has a series
A `prometheus` fact can name a `base` metric. When its query matches no series and the base metric has a series, the fact SHALL have the status `ok` with no rows, or 0 for a `scalar` fact; else `skipped` with a reason that names the base metric. The probe SHALL have the time scope of the query: `group(last_over_time(<base>[<range>]))` when the query holds `{range}`, else `group(<base>)` at the window end.

#### Scenario: An empty answer of a fact with a base metric
- **WHEN** a fixture Prometheus answers the query `sum by (row) (increase(x_total[{range}])) > 0` of a fact with the base metric `x_total{repo="{repo}"}` with an empty vector, and answers `group(last_over_time(x_total{repo="example/project"}[604800s]))` with one series
- **THEN** a `rows` fact has the status `ok`, the value `[]` and `n` 0, and a `scalar` fact has the status `ok` and the value 0

#### Scenario: An empty answer and no base series
- **WHEN** the fixture Prometheus also answers the read of the base metric with an empty vector
- **THEN** the fact has the status `skipped`, a null value and a reason that names the base metric

#### Scenario: An end-instant fact whose base has no series at the end
- **WHEN** a fact with the base `x_total{repo="{repo}"}` has the query `sum by (state) (x_total)` with no `{range}`, and the fixture Prometheus answers it with an empty vector, answers `group(last_over_time(x_total{repo="example/project"}[604800s]))` with one series, and answers `group(x_total{repo="example/project"})` with an empty vector
- **THEN** the fact has the status `skipped`, a null value and a reason that names the base metric and the window end, and the sent queries are the query and `group(x_total{repo="example/project"})`
### Requirement: An address that does not answer ends the reads of its reader kind
After a read that gets no answer from the network, a `ServiceRequestError` with no HTTP status, each later fact of that reader kind SHALL have the status `error` with the same reason, and the dispatcher SHALL send no request for it.

#### Scenario: An address that does not answer
- **WHEN** the fixture Prometheus refuses each connection, and the catalog holds three `prometheus` facts with three queries
- **THEN** the fake records the attempts of the first query only, and each fact has the status `error` with one reason
### Requirement: Facts on one answer share one read
The dispatcher SHALL send each distinct rendered query once, and SHALL give the answer to each fact that names that query.

#### Scenario: Two facts on the releases
- **WHEN** two `github` facts name the same query `repos/{repo}/releases` with two different `value` programs
- **THEN** the fake GitHub records one request for each page, and each fact has the value of its own program
### Requirement: A rows fact names only the workloads of the project namespaces
The loader SHALL refuse a `rows` fact that names `namespace` or `pod` in a `by` or `on` clause when its query, or its `base`, holds no matcher `namespace=~"{namespaces}"`. A fixed namespace alone SHALL NOT scope the fact. The refusal SHALL raise `RoadmapReviewError` that names the fact, the field (`query` or `base`) and the label. A `scalar` fact SHALL NOT be refused for its grouping, because its answer has no label.

#### Scenario: A grouping by namespace with no matcher is refused
- **WHEN** a fixture catalog holds the `rows` fact `prometheus.valkey_pods` with the query `max by (namespace, pod) (redis_memory_max_bytes == 0)`
- **THEN** the loader raises `RoadmapReviewError`, and the message names `prometheus.valkey_pods`, the field `query` and the label `namespace`

#### Scenario: A join on pod with no matcher is refused
- **WHEN** a fixture catalog holds the `rows` fact `prometheus.requests` with the query `sum by (resource) (kube_pod_container_resource_requests * on (pod) group_left() kube_pod_status_ready)`
- **THEN** the loader raises `RoadmapReviewError`, and the message names `prometheus.requests` and the label `pod`

#### Scenario: A negative namespace matcher does not scope a fact
- **WHEN** a fixture catalog holds the `rows` fact `prometheus.valkey_pods` with the query `max by (namespace, pod) (redis_memory_max_bytes{namespace!="kube-system"} == 0)`
- **THEN** the loader raises `RoadmapReviewError`, and the message names `prometheus.valkey_pods`

#### Scenario: A fixed namespace alone is refused
- **WHEN** a fixture catalog holds the old form of `prometheus.restarts`, with `namespace="devops"` in the query and in the base
- **THEN** the loader raises `RoadmapReviewError`, and the message names `prometheus.restarts`, the field `query` and the label `namespace`

#### Scenario: A fixed namespace next to the namespaces of the review loads
- **WHEN** a fixture catalog holds a `rows` fact by `namespace` whose query and base hold `{namespace=~"{namespaces}", namespace="argo-workflows"}`
- **THEN** the loader gives the catalog with that fact

#### Scenario: A base of all namespaces is refused
- **WHEN** a fixture catalog holds the `rows` fact `prometheus.valkey_pods` with the query `max by (namespace, pod) (redis_memory_max_bytes{namespace=~"{namespaces}"} == 0)` and the base `redis_memory_max_bytes`
- **THEN** the loader raises `RoadmapReviewError`, and the message names `prometheus.valkey_pods`, the field `base` and the label `namespace`

#### Scenario: A base in the project namespaces loads
- **WHEN** the same fact has the base `redis_memory_max_bytes{namespace=~"{namespaces}"}`
- **THEN** the loader gives the catalog with that fact and that base

#### Scenario: A grouping in the project namespaces loads
- **WHEN** a fixture catalog holds the `rows` fact `prometheus.valkey_pods` with the query `max by (namespace, pod) (redis_memory_max_bytes{namespace=~"{namespaces}"} == 0)`
- **THEN** the loader gives the catalog with that fact

#### Scenario: A scalar fact by namespace loads
- **WHEN** a fixture catalog holds the `scalar` fact `prometheus.pods` with the query `count(count by (namespace, pod) (kube_pod_info))`
- **THEN** the loader gives the catalog with that fact

#### Scenario: The shipped catalog scopes its workload rows
- **WHEN** the loader reads the shipped `catalog.yaml`, and each query is filled with the window placeholders and the namespace `devops`
- **THEN** the loader raises no error, the query and the `base` of each `rows` fact whose query names `namespace` or `pod` in a `by` or `on` clause hold `namespace=~"{namespaces}"` before the fill, and no filled query holds `{namespaces}`
### Requirement: The dispatcher keeps no row of a workload outside the project namespaces
When a Prometheus or Loki `rows` series holds a namespace label outside the namespaces of the review, or holds no namespace label and any non-`__name__` label outside `_SAFE_ROW_LABELS`, the fact SHALL have status `error` and null value. The reason SHALL name the fact and the first sorted offending label with no label value. Each shipped `rows` fact in `catalog.yaml` SHALL pass, and `dispatch.py`, `catalog.yaml`, and `docs/ROADMAP_WORKFLOW.md` SHALL state this default refusal.

#### Scenario: A row of another namespace
- **WHEN** `roadmap.project_review.namespaces` is `devops`, the query of the `rows` fact `prometheus.valkey_rows` is `sort_desc(sum without (instance) (redis_memory_used_bytes))`, and the fixture Prometheus answers a series with `namespace` `devops` and `pod` `valkey-0` and a series with `namespace` `other-project` and `pod` `database-0`
- **THEN** the fact has the status `error` and a null value, and the reason names `prometheus.valkey_rows` and `namespace`, and holds none of `other-project`, `database-0` and `valkey-0`

#### Scenario: A row with a workload label and no namespace
- **WHEN** the fixture Prometheus answers the same fact with a series with `pod` `database-0` and no `namespace`, or with `container` `database` and no `namespace`
- **THEN** the fact has the status `error`, and the reason names `pod` or `container` and holds no label value

#### Scenario: A row with an unknown label and no namespace
- **WHEN** the fixture Prometheus answers the same fact with a series with `name` `other-app` and no `namespace`
- **THEN** the fact has the status `error`, and the reason names `prometheus.valkey_rows` and `name` and holds no label value

#### Scenario: A row of another namespace in a label of the scrape or of Traefik
- **WHEN** the fixture Prometheus answers the same fact with a series with `namespace` `devops`, `exported_namespace` `other-project` and `exported_pod` `db-0`, or with a series with `service` `other-project-database-5432@kubernetes` and no `namespace`
- **THEN** the fact has the status `error`, and the reason names `exported_namespace` or `service` and holds no label value

#### Scenario: A Loki row of another namespace
- **WHEN** the fixture Loki answers the `rows` fact `loki.lines` with a series with `namespace` `other-project` and `container` `app`
- **THEN** the fact has the status `error`, and the reason names `loki.lines` and holds no `other-project`

#### Scenario: A row with no workload label
- **WHEN** the fixture Prometheus answers the `rows` fact with one series with only the label `resource`, or with only `namespace` `devops` and `pod` `valkey-0`, or with no label
- **THEN** the fact has the status `ok`, and its value is that one row

#### Scenario: A row with safe labels or a project namespace
- **WHEN** the fixture Prometheus answers a `rows` fact with one series holding only labels from `_SAFE_ROW_LABELS` (`resource`, `le`), or holding `namespace` `devops` with `name` `app`, or holding no label
- **THEN** the fact has the status `ok`, and its value is that row

#### Scenario: Shipped catalog rows pass the guard
- **WHEN** a test loads `catalog.yaml` and runs the guard on synthetic rows holding the kept labels of each `shape: rows` fact
- **THEN** every shipped `rows` fact passes the guard
### Requirement: The base metric of a fact is a metric of its query
The loader SHALL refuse a fact whose `base` metric name does not occur as a whole metric name in its query, unless the fact gives `base_reason`, a text that says why its base is another metric. The refusal SHALL raise `RoadmapReviewError` with a message that names the fact, the base metric and `base_reason`. The schema SHALL refuse `base_reason` in a fact with no `base`.

#### Scenario: A base of another metric is refused
- **WHEN** a fixture catalog holds the fact `prometheus.cuts` with the query `sum(increase(x_cuts_total[{range}]))` and the base `x_calls_total`
- **THEN** the loader raises `RoadmapReviewError`, and the message names `prometheus.cuts`, `x_calls_total` and `base_reason`

#### Scenario: A base of another metric with a reason loads
- **WHEN** the same fact also gives `base_reason` with a text
- **THEN** the loader gives the catalog with that fact

#### Scenario: A metric name inside a longer name does not count
- **WHEN** the query of the fact is `sum(increase(x_calls_total_bucket[{range}]))` and the base is `x_calls_total`
- **THEN** the loader raises `RoadmapReviewError`

#### Scenario: A reason with no base is refused
- **WHEN** a fixture fact gives `base_reason` and no `base`
- **THEN** the loader raises `RoadmapReviewError`, and the message names the fact and `base_reason`

#### Scenario: The shipped catalog loads
- **WHEN** the loader reads the shipped `catalog.yaml`
- **THEN** it raises no error
### Requirement: A fact can name the first time of its series
A fact MAY give `not_before`, a UTC time `YYYY-MM-DDTHH:MM:SSZ`. When the window starts before it, the dispatcher SHALL give the fact the status `skipped` with a reason that names that time, and SHALL send no request for it. The dry run SHALL show the condition.

#### Scenario: A window across the first time of a series
- **WHEN** a fixture catalog holds `prometheus.left` and `prometheus.right` with `not_before` `2026-11-14T22:29:00Z` and the pair of both with the tolerance 0.1, the window is the 7 days to `2026-11-16T00:00:00Z`, and the fixture Prometheus answers 48.43 for each query
- **THEN** `prometheus.left` is `ok` with 48.43, `prometheus.right` is `skipped` with a reason that names `2026-11-14T22:29:00Z`, the query of `prometheus.right` is not sent, and the review lists no disagreement

#### Scenario: A window after the first time of a series
- **WHEN** the window is the 1 day to `2026-11-16T00:00:00Z`, and the fixture Prometheus answers 48.43 for the left query and 15 for the right query
- **THEN** both facts are `ok`, and the review lists the disagreement of the pair

#### Scenario: The dry run shows the first time
- **WHEN** the plan of a dry run holds the fixture fact `prometheus.right`
- **THEN** the condition of its read says that the window starts at or after `2026-11-14T22:29:00Z`

#### Scenario: A time that is not UTC is refused
- **WHEN** a fixture fact gives `not_before` `2026-11-14T22:29:00+01:00`
- **THEN** the loader raises `RoadmapReviewError`, and the message names the fact and `not_before`
### Requirement: A path condition holds at the commits of the window
A `path:<path>` condition SHALL hold when the base and the head commits of the window hold the path, as `git ls-tree --name-only <commit> -- <path>` gives it, not the working tree. Else the fact SHALL be `skipped` with a reason that names the path and the commit. The dispatcher SHALL check each path once for each review. A git failure SHALL stop the review. The dry run SHALL list the two git commands.

#### Scenario: A base commit with no specs
- **WHEN** the window of a fixture repository has a base commit with no `openspec/specs` and a head commit with it, and the working tree holds `openspec/specs`
- **THEN** each `openspec` fact has the status `skipped`, a null value and a reason that names `openspec/specs` and the base commit, and the review starts no other git command for it

#### Scenario: The dry run lists the path checks
- **WHEN** a person runs `devops roadmap review run --last 7d --dry-run`
- **THEN** the output lists the git command `ls-tree --name-only` of `<base commit>` and of `<head commit>`, each with the path `openspec/specs`, and no program starts
### Requirement: A fact can give the reason of a missing series
A fact with no `base` MAY give `no_series_reason`, a text. When its query matches no series, the fact SHALL have the status `skipped` and that text as its reason. The schema SHALL refuse `no_series_reason` in a fact with a `base`.

#### Scenario: A gauge that no code emits yet
- **WHEN** a fixture fact with no `base` gives the `no_series_reason` "No code emits this gauge before #4911." and the fixture Prometheus answers its query with an empty vector
- **THEN** the fact has the status `skipped`, a null value and the reason "No code emits this gauge before #4911."

#### Scenario: A reason of a missing series with a base is refused
- **WHEN** a fixture fact gives `no_series_reason` and `base`
- **THEN** the loader raises `RoadmapReviewError`, and the message names the fact
### Requirement: Time-sliced long regex Loki metric queries
`read_loki()` SHALL split additive regex or multi-stream `count_over_time(... [<N>s])` metric queries (with optional outer `topk(k, ...)`) whose range exceeds 12 hours (`43200s`) into contiguous slices of at most 12 hours, sum matching label vectors across all slices, and apply `topk(k)` after summation.

#### Scenario: Seven-day topk regex count_over_time query is sliced and summed accurately
- **WHEN** `read_loki()` executes `topk(2, sum by (namespace, container) (count_over_time({namespace=~"a|b"} |~ "(?i)error" [172800s])))` at window end `at`.
- **THEN** `read_loki()` sends 4 contiguous `43200s` sub-queries without outer `topk`, sums values per `(namespace, container)` across all 4 slices, returns only the top 2 combined series sorted descending, and records 4 Loki reads.
### Requirement: The review reads the namespaces of its repository
A review SHALL resolve its namespaces once, before its first fact and before the SRE section. They SHALL be the setting `roadmap.project_review.namespaces` when it lists names, else the namespaces that carry the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` of its repository. Each fact, the row check of each `rows` fact and the SRE section SHALL use that one result. When no namespace carries the labels, each fact that holds `{namespaces}` SHALL be skipped with a reason.

#### Scenario: The review reads the namespaces of its repository
- **WHEN** a review runs for a repository with no labeled namespace
- **THEN** each fact that holds `{namespaces}` is `skipped`, its reason says that no namespace carries the labels, and its query holds `<namespaces of the repository labels>` and no `namespace=~""`

#### Scenario: A rows fact before the first namespaces fact reads the labeled namespaces
- **WHEN** a review with an empty setting reads a `rows` fact before the first fact that holds `{namespaces}`
- **THEN** the dispatcher sends the read of the labels once, before the first fact query, and the rows fact is checked against the labeled namespaces

#### Scenario: The run gives one result to the SRE section
- **WHEN** a review runs with an empty setting
- **THEN** the review sends the read of the labels once, and the SRE section gets the namespaces of that read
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
