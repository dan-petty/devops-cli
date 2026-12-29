## ADDED Requirements

### Requirement: The proxy reads Prometheus on TCP 9090 for the stage pod
The ConfigMap of `k8s/devops/agent-egress/config.yaml` SHALL hold one bind on port 9090 with an HTTP listener named `prometheus-read`. Its route `prometheus-read` SHALL match only GET of the exact paths `/api/v1/rules`, `/api/v1/query` and `/api/v1/query_range`, with the backend `prometheus-server.monitoring.svc.cluster.local:9090`. The Deployment and the Service `agent-egress` SHALL expose port 9090 with the name `http-prometheus`.

#### Scenario: Network policy validation
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs
- **THEN** the command exits 0 with the updated `k8s/devops/networkpolicy.yaml` and `k8s/devops/agent-egress/`

#### Scenario: Rendered proxy route
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** the ConfigMap `agent-egress` holds the port 9090 HTTP route `prometheus-read` with GET only and the three exact paths, and the Deployment and Service expose `http-prometheus` on port 9090

#### Scenario: The policy lints
- **WHEN** `uv run devops k8s lint k8s/devops` runs
- **THEN** the command exits 0

#### Scenario: The proxy refuses the other endpoints of Prometheus
- **WHEN** a request through `http://agent-egress.devops.svc.cluster.local:9090` is `GET` of one of the three paths, or is `POST /api/v1/query`, `POST` or `PUT /-/quit`, `POST /-/reload`, `POST /api/v1/write`, `POST /api/v1/otlp/v1/metrics`, `GET /api/v1/rules/../../../-/quit`, or the same traversal path with `%2f`
- **THEN** the three GET reads answer 200 with their query, and the other requests answer 404 and reach no Prometheus server

### Requirement: The stage pod has no egress rule to Prometheus on TCP 9090
The NetworkPolicies `agent-egress-client` and `agent-egress-ingress` SHALL admit TCP 9090 beside TCP 3128. The policy `agent-egress-egress` SHALL admit TCP 9090 to namespace `monitoring` only. No NetworkPolicy of `k8s/devops` SHALL select `app.kubernetes.io/component: roadmap-stage` and admit egress to namespace `monitoring` on TCP 9090.

#### Scenario: Rendered proxy policies
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** the policies `agent-egress-client` and `agent-egress-ingress` admit TCP 9090, and `agent-egress-egress` admits TCP 9090 to namespace `monitoring`

#### Scenario: No stage pod egress to Prometheus
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** no NetworkPolicy selects `app.kubernetes.io/component: roadmap-stage` and admits egress to namespace `monitoring` on TCP 9090, and `roadmap-stage-prometheus-egress` is absent

#### Scenario: The stage pod keeps its other egress
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** the policies `roadmap-stage-alertmanager-egress` and `roadmap-stage-cache-egress` still select `app.kubernetes.io/component: roadmap-stage` on TCP 9093 and TCP 6379

### Requirement: The stage Workflow gives prepare the proxy read URL
The `prepare` container of `k8s/devops/workflowtemplate-stage.yaml` SHALL hold `DEVOPS_CLI_PROMETHEUS_URL` equal to `http://agent-egress.devops.svc.cluster.local:9090`.

#### Scenario: The prepare container names the proxy port
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** the `prepare` container holds `DEVOPS_CLI_PROMETHEUS_URL` equal to `http://agent-egress.devops.svc.cluster.local:9090`, and the `agent` and `main` containers hold none

### Requirement: Pending an agent: the stage pod reads Prometheus after the release
After the release and after the ingress policy of namespace `monitoring` in `dan-petty/homelab` admits the proxy pods on TCP 9090 and removes the rule for the pods of `roadmap-stage` (dan-petty/homelab#2528), an agent SHALL run the Prometheus probe through the proxy and post its result in one comment on the item.

#### Scenario: Live Prometheus probe after release
- **WHEN** an agent runs `uv run devops k8s probe --label app.kubernetes.io/name=devops-cli-job --label app.kubernetes.io/component=roadmap-stage --url "http://agent-egress.devops.svc.cluster.local:9090/api/v1/rules"` earliest the day after the release and latest 14 days after the release, after dan-petty/homelab#2528 admits the proxy pods and removes the rule for the pods of `roadmap-stage`
- **THEN** the command prints `status=200` and the agent posts one comment with that output

## MODIFIED Requirements

### Requirement: The cluster document names what a cluster Job reaches
`docs/CLUSTER.md` SHALL name the services that a cluster Job reaches and the ones that it does not: Qdrant on TCP 6333 for each Job, Prometheus on TCP 9090 for the pod of CronJob `openrouter-reconcile` and, through the proxy `agent-egress`, for the pods of WorkflowTemplate `roadmap-stage`, Alertmanager on TCP 9093 for the pods of WorkflowTemplate `roadmap-stage`, Loki only through an egress rule, today the grade-check and outcome-fit pods, and Grafana and Argo CD for no Job.

#### Scenario: The wrong sentence is gone
- **WHEN** `git grep -n "Commands that need Qdrant" docs/CLUSTER.md` runs
- **THEN** it prints nothing and exits non-zero

#### Scenario: The docs check passes
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` runs on the corrected `docs/CLUSTER.md`
- **THEN** the hook exits 0, and each setting key and each flag that the sentence names is one that the code declares

#### Scenario: The stage network bullet names Alertmanager
- **WHEN** a person reads the Network bullet of the Stage Jobs section of `docs/CLUSTER.md`
- **THEN** the bullet names the egress of `roadmap-stage-alertmanager-egress` to Alertmanager on TCP 9093 and does not say that no egress policy of namespace `devops` selects the component `roadmap-stage`

#### Scenario: The stage network bullet names Prometheus
- **WHEN** a person reads the Network bullet of the Stage Jobs section of `docs/CLUSTER.md`
- **THEN** the bullet says that the pod reaches Prometheus on TCP 9090 only through the proxy `agent-egress` and its GET-only route `prometheus-read`, that the pod has no egress rule for namespace `monitoring` on TCP 9090, and that `dan-petty/homelab#2528` admits the proxy pods and removes the rule for the pods of `roadmap-stage`
