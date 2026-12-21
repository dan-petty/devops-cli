## ADDED Requirements

### Requirement: A runner fact selects the Jobs or pods of the repository by their labels
Each runner fact SHALL join `kube_job_labels` or `kube_pod_labels` on `{owner_label}` and `{repo_label}`, and SHALL name no fixed namespace. A Job fact SHALL give `not_before` `2026-12-03T18:19:00Z`, and a pod fact SHALL give `not_before` `2026-12-08T22:50:00Z`: the first times of the label series.

#### Scenario: A Job of another repository does not count
- **WHEN** promtool evaluates the query of the shipped `prometheus.runner_jobs_slo2` for `example/project` over a slow review Job and a fast fix-checks Job of `example/project`, and a fast fix-checks Job of `example/other`
- **THEN** the value is 0.5

#### Scenario: A pod of another repository does not count
- **WHEN** promtool evaluates the query of the shipped `prometheus.runner_memory_p90` or `prometheus.runner_cpu_max` for `example/project` over a runner pod of `example/project` and a larger runner pod of `example/other`
- **THEN** the value is the value of the pod of `example/project`

#### Scenario: Each shipped runner fact holds the label placeholders
- **WHEN** a test reads each shipped fact whose query names `kube_job_status_*` or the runner pods and holds no `{namespaces}`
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

## MODIFIED Requirements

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
