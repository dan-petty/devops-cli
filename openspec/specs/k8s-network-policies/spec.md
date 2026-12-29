# k8s-network-policies Specification

## Purpose
The isolation invariants of the NetworkPolicies of the product base `k8s/devops`.

## Requirements

### Requirement: Egress to Qdrant on TCP 6333
The devops perimeter SHALL admit egress from the pods of namespace `devops` to namespace `llm` on TCP 6333 only.

#### Scenario: The policy admits the Qdrant port
- **WHEN** a throwaway pod in namespace `devops` runs `nc -w 3 qdrant.llm.svc.cluster.local 6333` and `nc -w 3 qdrant.llm.svc.cluster.local 6334`, started with `kubectl run --rm -i --restart=Never`
- **THEN** the connect to TCP 6333 succeeds, and the connect to TCP 6334 times out

### Requirement: Argo Workflow pods reach the API server on TCP 6443 only
The stack SHALL hold NetworkPolicy `argo-workflow-egress`. It SHALL select each pod with the label key `workflows.argoproj.io/workflow` (operator `Exists`) and set `policyTypes: [Egress]`. Its rule for the API server SHALL admit TCP 6443 to the private ranges `10.0.0.0/8`, `172.16.0.0/12` and `192.168.0.0/16` only. Its other rule SHALL admit TCP 8333 of namespace `object-store`.

#### Scenario: The rendered Workflow policy
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders `k8s/devops`
- **THEN** the check passes only when `argo-workflow-egress` admits an agent pod to no public address

### Requirement: Only the Service pod and the Workflow pods reach the API server
Only `roadmap-service-egress` and `argo-workflow-egress` SHALL hold an egress rule on TCP 6443. The pod templates of the CronJobs `devops-cli`, `devops-cli-runner` and `roadmap-stage` SHALL carry no label `workflows.argoproj.io/workflow`, so no Job pod reaches the API server.

#### Scenario: A third policy with TCP 6443
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on a tree where a NetworkPolicy other than the two holds an egress rule on TCP 6443
- **THEN** it exits non-zero

#### Scenario: A Job pod template with the Workflow label
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on a tree whose CronJob `devops-cli-runner` gives its pod the label `workflows.argoproj.io/workflow`
- **THEN** it exits non-zero

### Requirement: Egress to the browser on TCP 3000
The policy `browser-check-client` in `k8s/devops/networkpolicy-research.yaml` SHALL admit TCP 3000 to namespace `research` from the pods of namespace `devops` with the label `browser-client: "true"` only, and MUST NOT admit that port from a pod that carries no such label.

#### Scenario: The kube-linter row accepts the policy
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the policy file
- **THEN** the check exits 0

#### Scenario: A pod with no browser client label gets no egress to the port
- **WHEN** `uv run devops k8s browser-check` runs on the cluster after Application `devops` syncs
- **THEN** the label probe pod, which carries no `browser-client` label, gets no connection to TCP 3000 of the browser Service, and the check Job pod, which carries the label, loads the public page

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

### Requirement: The roadmap Service egress to the browser server selects its pod
The policy `roadmap-service-to-browser` in `k8s/devops/networkpolicy-research.yaml` SHALL admit TCP 3000 to namespace `research` from the pods that carry the label `app.kubernetes.io/name: roadmap-service` and the label `browser-client: "true"` only.

#### Scenario: The rendered policy names the two labels
- **WHEN** `kubectl kustomize k8s/devops` renders the base on the change
- **THEN** the `podSelector` of `roadmap-service-to-browser` holds the label `app.kubernetes.io/name: roadmap-service` and the label `browser-client: "true"`

#### Scenario: The roadmap Service pod keeps its path to the browser server
- **WHEN** `uv run devops k8s browser-check` runs on the cluster after Application `devops` syncs
- **THEN** a pod of Deployment `roadmap-service` reaches TCP 3000 of the browser Service, because its pod template carries the label

### Requirement: The cluster document names the egress control of the browser server
`docs/CLUSTER.md` MUST say that the egress policies of namespace `devops` select the pods that reach the browser server, and MUST NOT say that the ingress policy of the server admits only pods with the label `browser-client`.

#### Scenario: The Access and The check bullets name the egress policies
- **WHEN** a person reads the bullets Access and The check of the section Browser server of `docs/CLUSTER.md`
- **THEN** each bullet says that the egress policies of namespace `devops` select the pods that reach TCP 3000 of the browser server, and neither bullet says that the ingress policy of the server admits only a pod with the label `browser-client`

#### Scenario: The docs check accepts the corrected document
- **WHEN** `uv run devops docs check` runs on the change
- **THEN** the check exits 0

### Requirement: Egress to Alertmanager on TCP 9093
The NetworkPolicy `roadmap-stage-alertmanager-egress` in `k8s/devops/networkpolicy.yaml` SHALL select the pods of namespace `devops` with the label `app.kubernetes.io/component: roadmap-stage`, set `policyTypes: [Egress]`, and admit TCP 9093 to the Alertmanager pods of namespace `monitoring` only.

#### Scenario: Network policy validation
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs
- **THEN** the command exits 0 with the updated `k8s/devops/networkpolicy.yaml`

#### Scenario: Rendered egress policy
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** the NetworkPolicy `roadmap-stage-alertmanager-egress` holds podSelector `app.kubernetes.io/component: roadmap-stage`, `policyTypes: [Egress]`, and one egress rule to namespace `monitoring` with podSelector `app.kubernetes.io/name: alertmanager` on TCP 9093

#### Scenario: The policy lints
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the command exits 0

### Requirement: Pending an agent after the release
After the release and after the ingress policy of namespace `monitoring` in dan-petty/homelab admits the stage pod label, an agent SHALL run the Alertmanager probe and post its result in one comment on the item.

#### Scenario: Live Alertmanager probe after release
- **WHEN** an agent runs `uv run devops k8s probe --label app.kubernetes.io/name=devops-cli-job --label app.kubernetes.io/component=roadmap-stage --url "$(uv run devops config get roadmap.incident.alertmanager_url)/api/v2/alerts?active=true&silenced=false&inhibited=false"` with `roadmap.incident.alertmanager_url` set to the cluster Alertmanager base URL, earliest the day after the release and latest 14 days after the release, after dan-petty/homelab#1575 admits roadmap-stage pods to Alertmanager
- **THEN** the command prints `status=200` and the agent posts one comment with that output

### Requirement: Egress to SearXNG on TCP 8080
In namespace `devops`, only the four policies of `k8s/devops/networkpolicy-research.yaml` with a name that starts with `searxng-` SHALL give egress to SearXNG in namespace `research` on TCP 8080. They SHALL select the pod of the roadmap Service and the Workflow pods `roadmap-alternatives`, `roadmap-refine` and `roadmap-task`.

#### Scenario: The rendered policies name the four clients
- **WHEN** a person runs `kubectl kustomize k8s/devops` and reads the egress rules to namespace `research` on TCP 8080
- **THEN** only `searxng-clients`, `searxng-alternatives-clients`, `searxng-refine-clients` and `searxng-task-clients` hold one
- **AND** none of them selects the label `app.kubernetes.io/component: roadmap-stage` or the pod of a runner Job

### Requirement: Each NetworkPolicy has one type
Each NetworkPolicy of `k8s/devops` SHALL have the type `Ingress` or the type `Egress`, and SHALL NOT have both. A policy with no `policyTypes` counts with the types that the API server gives it: `Ingress`, and also `Egress` when it has an egress rule.

#### Scenario: A policy with both types
- **WHEN** `uv run devops k8s lint k8s/devops` runs on a tree where a NetworkPolicy has `policyTypes: [Ingress, Egress]`, or has an egress rule and no `policyTypes`
- **THEN** it exits non-zero and names the check `network-policy-one-type` and the policy

#### Scenario: The policies of the proxy
- **WHEN** `uv run devops k8s lint k8s/devops` runs on the committed tree
- **THEN** it exits 0, and the policies `agent-egress-ingress` and `agent-egress-egress` select the pods of the proxy with one type each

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
