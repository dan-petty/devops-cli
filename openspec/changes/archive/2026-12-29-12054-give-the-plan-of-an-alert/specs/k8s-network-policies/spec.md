## ADDED Requirements

### Requirement: Egress to Prometheus on TCP 9090 for the stage pods
The NetworkPolicy `roadmap-stage-prometheus-egress` in `k8s/devops/networkpolicy.yaml` SHALL select the pods of namespace `devops` with the label `app.kubernetes.io/component: roadmap-stage`, set `policyTypes: [Egress]`, and admit TCP 9090 to the Prometheus pods of namespace `monitoring` only.

#### Scenario: Network policy validation
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs
- **THEN** the command exits 0 with the updated `k8s/devops/networkpolicy.yaml`

#### Scenario: Rendered egress policy
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** the NetworkPolicy `roadmap-stage-prometheus-egress` holds podSelector `app.kubernetes.io/component: roadmap-stage`, `policyTypes: [Egress]`, and one egress rule to namespace `monitoring` on TCP 9090

#### Scenario: The policy lints
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the command exits 0

#### Scenario: The stage pod keeps its other egress
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** the policies `roadmap-stage-alertmanager-egress` and `roadmap-stage-cache-egress` still select `app.kubernetes.io/component: roadmap-stage` on TCP 9093 and TCP 6379

### Requirement: Pending an agent: the stage pod reads Prometheus after the release
After the release and after the ingress policy of namespace `monitoring` in `dan-petty/homelab` admits the stage pod label on TCP 9090, an agent SHALL run the Prometheus probe and post its result in one comment on the item.

#### Scenario: Live Prometheus probe after release
- **WHEN** an agent runs `uv run devops k8s probe --label app.kubernetes.io/name=devops-cli-job --label app.kubernetes.io/component=roadmap-stage --url "$(uv run devops config get prometheus.url)/api/v1/rules"` with `prometheus.url` set to the cluster Prometheus base URL, earliest the day after the release and latest 14 days after the release, after the ingress policy admits roadmap-stage pods to Prometheus
- **THEN** the command prints `status=200` and the agent posts one comment with that output

## MODIFIED Requirements

### Requirement: The cluster document names what a cluster Job reaches
`docs/CLUSTER.md` SHALL name the services that a cluster Job reaches and the ones that it does not: Qdrant on TCP 6333 for each Job, Prometheus on TCP 9090 for the pod of CronJob `openrouter-reconcile` and for the pods of WorkflowTemplate `roadmap-stage`, Alertmanager on TCP 9093 for the pods of WorkflowTemplate `roadmap-stage`, Loki only through an egress rule, today the grade-check and outcome-fit pods, and Grafana and Argo CD for no Job.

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
- **THEN** the bullet names the egress of `roadmap-stage-prometheus-egress` to Prometheus on TCP 9090, and names the ingress change that the same read needs in `dan-petty/homelab`
