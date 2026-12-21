## MODIFIED Requirements

### Requirement: The dispatcher fills the placeholders of the window
Before it sends a query, the dispatcher SHALL replace each placeholder: `{start}` and `{end}` with the UTC times of the window (`YYYY-MM-DDTHH:MM:SSZ`), `{range}` with the window length in whole seconds and the unit `s`, `{base}` and `{head}` with the two commits, `{repo}` with `owner/name`, `{name_slug}` with `RepoRef.name_slug` of the repository, and `{namespaces}` with the namespaces of the review joined with `|`. It SHALL keep every other brace.

#### Scenario: The placeholders of a PromQL query
- **WHEN** the window is the 7 days to `2026-11-11T14:51:23Z` of `example/project`, and a fact query is `sum(increase(devops_cli_service_jobs_total{repo="{repo}"}[{range}]))`
- **THEN** the sent query is `sum(increase(devops_cli_service_jobs_total{repo="example/project"}[604800s]))`

#### Scenario: The name slug of a Job name
- **WHEN** the repository is `Example/My.Project`, and a fact query is `kube_job_status_start_time{job_name=~"devops-cli-implement-{name_slug}-.+"}`
- **THEN** the sent query is `kube_job_status_start_time{job_name=~"devops-cli-implement-my-project-.+"}`

#### Scenario: The project namespaces of a workload query
- **WHEN** `roadmap.project_review.namespaces` is `devops` and `llm`, and the query of a `rows` fact is `max by (namespace, pod) (redis_memory_max_bytes{namespace=~"{namespaces}"} == 0)`
- **THEN** the dispatcher sends `max by (namespace, pod) (redis_memory_max_bytes{namespace=~"devops|llm"} == 0)` to the fixture Prometheus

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
- **THEN** the loader raises no error, each `rows` fact whose query names `namespace` or `pod` in a `by` or `on` clause holds a positive namespace matcher in its query and in its `base` after the fill, and no filled query holds `{namespaces}`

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

## REMOVED Requirements

### Requirement: The project namespaces are a setting
**Reason**: #10659 made the empty list the default, so the settings load no longer refuses it. The requirement "The project namespaces setting overrides the read of the labels" holds the other rules of the setting and adds the dry run with an empty setting.
**Migration**: Leave `roadmap.project_review.namespaces` empty to read the labeled namespaces of each repository, or list names to override them in every review.

## ADDED Requirements

### Requirement: The project namespaces setting overrides the read of the labels
The setting `roadmap.project_review.namespaces` SHALL be empty by default. The settings load SHALL refuse each name that is not an RFC 1123 label. When the setting lists names, every review SHALL read those names and SHALL send no read of the labels. The dry run SHALL fill `{namespaces}` from the setting when it lists names, else with the placeholder `<namespaces of the repository labels>`, and SHALL then list the read of the labels.

#### Scenario: A name that is not an RFC 1123 label is refused
- **WHEN** the settings of the project review are loaded with `namespaces` set to `["devops|.*"]`, `["Devops"]` or `["-devops"]`
- **THEN** the load raises a validation error at `namespaces`

#### Scenario: A dry run prints the project namespaces and sends no request
- **WHEN** a person runs `devops roadmap review run --last 7d --repo example/project --dry-run` with `roadmap.project_review.namespaces` set to `devops` and `agents`, with fakes that record each request and each process
- **THEN** the output holds `namespace=~"devops|agents"`, the output holds no `{namespaces}` and no read of `kube_namespace_labels`, and each fake records 0 calls

#### Scenario: A dry run with an empty setting plans the read of the labels
- **WHEN** a person runs the same dry run with `roadmap.project_review.namespaces` empty and `prometheus.url` set
- **THEN** the output holds `namespace=~"<namespaces of the repository labels>"` and the read of `kube_namespace_labels` of `example/project` before the reads of the catalog, the output holds no `namespace=~""`, and each fake records 0 calls

#### Scenario: A configured setting sends no read of the labels
- **WHEN** a review runs with `roadmap.project_review.namespaces` set to `devops`
- **THEN** the review sends no read of `kube_namespace_labels`, and the namespaces of the review are `devops`


### Requirement: A fact on a fixed namespace reads it only in the review of its repository
A shipped fact whose query names a fixed namespace SHALL also hold `{namespaces}`, unless its query scopes the repository with `{repo}` or `{name_slug}`, or its definition says that it counts all repositories or the cluster ingress. A test SHALL name each such exception with its reason.

#### Scenario: The shipped catalog passes with its named exceptions
- **WHEN** a test reads each shipped fact whose query or base holds `namespace="…"`, a selector of the Traefik service of the roadmap Service or a selector of a Gateway
- **THEN** each fact holds `{namespaces}` in its query and in its base, except `prometheus.runner_jobs_slo2`, `prometheus.runner_jobs_started`, `prometheus.runner_memory_p90`, `prometheus.runner_cpu_max`, `loki.alternatives_checks`, `prometheus.ingress_codes`, `prometheus.private_ingress_latency_p95` and `prometheus.private_ingress_5xx_share`

#### Scenario: The memory of Argo Workflows reads only in the review that owns the namespace
- **WHEN** promtool evaluates `prometheus.argo_workflows_memory` on a series of `argo-workflows` and a series of `devops`, with the namespaces `devops` and `llm`, and then with the namespace `argo-workflows`
- **THEN** the first answer has no sample, and the second answer has the row of `argo-workflows`

#### Scenario: The SRE capacity reads the namespaces of the review
- **WHEN** the SRE section reads the Service capacity and saturation with the namespace `devops`, and then with no namespace and a reason
- **THEN** each first query holds `namespace=~"devops"` and no `namespace="devops"`, and with no namespace the capacity is empty, no capacity query is sent, and the saturation has no value and the reason
