# roadmap-project-review-namespaces Specification

## Purpose

Define how a project review finds the namespaces of its repository: the setting override, the facts on a fixed namespace and a failed read of the namespace labels (#10853, #10854).

## Requirements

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
A shipped fact whose query names a fixed namespace SHALL also hold `{namespaces}`, unless its query scopes the repository with `{repo}`, or its definition says that it counts all repositories or the cluster ingress. A test SHALL name each such exception with its reason.

#### Scenario: The shipped catalog passes with its named exceptions
- **WHEN** a test reads each shipped fact whose query or base holds `namespace="…"`, a selector of the Traefik service of the roadmap Service or a selector of a Gateway
- **THEN** each fact holds `{namespaces}` in its query and in its base, except `loki.alternatives_checks`, `prometheus.ingress_codes`, `prometheus.private_ingress_latency_p95` and `prometheus.private_ingress_5xx_share`

#### Scenario: The memory of Argo Workflows reads only in the review that owns the namespace
- **WHEN** promtool evaluates `prometheus.argo_workflows_memory` on a series of `argo-workflows` and a series of `devops`, with the namespaces `devops` and `llm`, and then with the namespace `argo-workflows`
- **THEN** the first answer has no sample, and the second answer has the row of `argo-workflows`

#### Scenario: The SRE capacity reads the namespaces of the review
- **WHEN** the SRE section reads the Service capacity and saturation with the namespace `devops`, and then with no namespace and a reason
- **THEN** each first query holds `namespace=~"devops"` and no `namespace="devops"`, and with no namespace the capacity is empty, no capacity query is sent, and the saturation has no value and the reason

### Requirement: A failed read of the namespace labels is an error
When the read of the labels of the repository fails, each fact that holds `{namespaces}` SHALL have the status `error`, and its reason SHALL give the error of the read. The reason SHALL NOT be the text of a missing label. The other facts of the review SHALL be read. When `prometheus.url` has no value, each such fact SHALL be `skipped`, and the reason SHALL name the setting `prometheus.url`.

#### Scenario: A 503 answer to the read of the labels
- **WHEN** the fixture Prometheus answers the read of the labels with the status 503, or with a page that is not JSON
- **THEN** each fact that holds `{namespaces}` is `error`, its reason holds the error of the read and not the text of a missing label, and a fact with no `{namespaces}` is `ok`

#### Scenario: No address of Prometheus
- **WHEN** `prometheus.url` has no value, `loki.url` is set and a Loki fact holds `{namespaces}`
- **THEN** the fact is `skipped`, its reason names `prometheus.url`, and the review sends no request

### Requirement: A runner fact selects the Jobs or pods of the repository by their labels

Each runner fact SHALL join `kube_job_labels` or `kube_pod_labels` on `{owner_label}` and `{repo_label}`, and SHALL name no fixed namespace. A Job fact SHALL give `not_before` `2026-12-03T18:19:00Z`, and a pod fact SHALL give `not_before` `2026-12-08T22:50:00Z`: the first times of the label series.

#### Scenario: A Job of another repository does not count
- **WHEN** promtool evaluates the query of the shipped `prometheus.runner_jobs_slo2` for `example/project` over a slow review Job and a fast fix-checks Job of `example/project`, and a fast fix-checks Job of `example/other`
- **THEN** the value is 0.5

#### Scenario: A pod of another repository does not count
- **WHEN** promtool evaluates the query of the shipped `prometheus.runner_memory_p90` or `prometheus.runner_cpu_max` for `example/project` over an implement Workflow pod of `example/project` with container `main` and a larger implement Workflow pod of `example/other` with container `main`
- **THEN** the value is the value of the pod of `example/project`

#### Scenario: Each shipped runner fact holds the label placeholders
- **WHEN** a test reads each shipped fact whose query names `kube_job_status_*`, `kube_pod_start_time` or the Workflow pod label and holds no `{namespaces}`
- **THEN** each such query holds `{owner_label}` and `{repo_label}`, and the runner facts are `prometheus.runner_jobs_slo2`, `prometheus.runner_jobs_started`, `prometheus.runner_memory_p90` and `prometheus.runner_cpu_max`

### Requirement: Gateway spend reads the spend of the repository and says what it leaves out
The shipped fact `prometheus.gateway_spend` SHALL read `litellm_spend_metric_total` with the matcher `repo="{repo}"`, and its base SHALL be `litellm_spend_metric_total{repo!="None"}`. Its definition SHALL say that the spend with no repository is not in the value.

#### Scenario: The query of a repository
- **WHEN** the review fills the query of `prometheus.gateway_spend` for `dan-petty/devops-cli`
- **THEN** the query holds `repo="dan-petty/devops-cli"`, and the definition holds `with no repository`

#### Scenario: Spend of other repositories and spend with no repository
- **WHEN** promtool evaluates the query for `example/project` over spend series of `example/project`, `example/other` and `None`
- **THEN** the value is the spend increase of `example/project` only

### Requirement: A fact on a metric with no repo label says that it counts all repositories
Each shipped fact whose query reads `devops_cli_ai_spend_usd_total`, `devops_cli_roadmap_tool_calls_total` or `devops_cli_roadmap_tool_cuts_total` SHALL hold `of all repositories` in its definition. The summaries of the spend and the agentic jobs SHALL say `of all repositories` for the CLI spend, the Job spend and the tool calls. The label of `prometheus.cli_spend` SHALL be `CLI model spend (all repositories)`.

#### Scenario: The shipped catalog marks each such fact
- **WHEN** a test reads each shipped fact on one of the three metrics
- **THEN** each definition holds `of all repositories`

#### Scenario: The spend summary names the scope
- **WHEN** the spend section summary is built from a gateway spend of 2 USD and a CLI spend of 5 USD
- **THEN** the summary holds `CLI spend of all repositories of $5.00`

### Requirement: The Service ConfigMap changes are read from its resourceVersion only in the review of namespace devops
The self-improvement section SHALL count the changes of the ConfigMap `devops-cli-config` with `max(changes(kube_configmap_metadata_resource_version{namespace="devops", namespace=~"{namespaces}", configmap="devops-cli-config"}[{range}]))`. With no namespace in the review, it SHALL send no ConfigMap read. A count above 0 SHALL add the config change row `live-configmap` with the count.

#### Scenario: The review of namespace devops shows the count
- **WHEN** the self-improvement section runs with the namespace `devops`, and the fixture Prometheus answers the ConfigMap query with 3
- **THEN** the sent query holds `kube_configmap_metadata_resource_version` and `namespace=~"devops"`, and the config changes hold the row `live-configmap` with the changes 3

#### Scenario: Another review adds no row
- **WHEN** the section runs with the namespace `homelab-ns`, and then with no namespace and a reason
- **THEN** the first query holds `namespace=~"homelab-ns"` and gets no series, the second run sends no ConfigMap query, and neither run adds a config change row

#### Scenario: The dry run plans the read in the namespaces of the review
- **WHEN** the dry run plans the self-improvement reads with the namespaces `devops|llm`
- **THEN** the planned read of `self_improvement.config_changes` holds `namespace=~"devops|llm"`
- **AND** its condition says that the review has namespaces
