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
