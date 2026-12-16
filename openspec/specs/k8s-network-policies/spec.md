# k8s-network-policies Specification

## Purpose
The isolation invariants of the NetworkPolicies of the product base `k8s/devops`.

## Requirements

### Requirement: Egress to Qdrant on TCP 6333
The devops perimeter SHALL admit egress from the pods of namespace `devops` to namespace `llm` on TCP 6333 only.

#### Scenario: The policy admits the Qdrant port
- **WHEN** a throwaway pod in namespace `devops` runs `nc -w 3 qdrant.llm.svc.cluster.local 6333` and `nc -w 3 qdrant.llm.svc.cluster.local 6334`, started with `kubectl run --rm -i --restart=Never`
- **THEN** the connect to TCP 6333 succeeds, and the connect to TCP 6334 times out

### Requirement: The planner run Job denies all egress
The stack SHALL hold NetworkPolicy `devops-cli-scan-run` selecting `app.kubernetes.io/name: devops-cli-scan-run` with `policyTypes: [Egress]` and no egress rule. The default perimeter policies `devops-default-perimeter-ingress` and `devops-default-perimeter-egress` SHALL exclude `devops-cli-scan-run` so the scan pod reaches no network (ADR 0076).

#### Scenario: The egress rules of the planner run Job pod
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders `k8s/devops`
- **THEN** `devops-cli-scan-run` is the sole NetworkPolicy selecting the pod of CronJob `devops-cli-scan-run` and holds `Egress` with no egress rule

#### Scenario: A pod with the planner label reaches no address
- **WHEN** a throwaway pod with the label `app.kubernetes.io/name: devops-cli-scan-run` in namespace `devops` runs `nc -w 3 <CoreDNS Service address> 53`, started with `kubectl run --rm -i --restart=Never`
- **THEN** the connect times out, so the pod reaches not even DNS

### Requirement: Argo Workflow pods reach the API server on TCP 6443 only
The stack SHALL hold NetworkPolicy `argo-workflow-egress`. It SHALL select each pod with the label key `workflows.argoproj.io/workflow` (operator `Exists`), set `policyTypes: [Egress]`, and hold one egress rule: TCP 6443 to `0.0.0.0/0` with `169.254.169.254/32` excluded.

#### Scenario: The rendered Workflow policy
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders `k8s/devops`
- **THEN** the check passes only when `argo-workflow-egress` has the selector, the type and the one rule of this requirement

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
`docs/CLUSTER.md` SHALL name the services that a cluster Job reaches and the ones that it does not: Qdrant on TCP 6333 for each Job but the planner run Job, Prometheus on TCP 9090 for the pod of CronJob `openrouter-reconcile`, Alertmanager on TCP 9093 for the pods of WorkflowTemplate `roadmap-stage`, Loki only through an egress rule, today the grade-check pods, Grafana and Argo CD for no Job, and a repository checkout in the planner run Job alone.

#### Scenario: The wrong sentence is gone
- **WHEN** `git grep -n "Commands that need Qdrant" docs/CLUSTER.md` runs
- **THEN** it prints nothing and exits non-zero

#### Scenario: The docs check passes
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` runs on the corrected `docs/CLUSTER.md`
- **THEN** the hook exits 0, and each setting key and each flag that the sentence names is one that the code declares

#### Scenario: The stage network bullet names Alertmanager
- **WHEN** a person reads the Network bullet of the Stage Jobs section of `docs/CLUSTER.md`
- **THEN** the bullet names the egress of `roadmap-stage-alertmanager-egress` to Alertmanager on TCP 9093 and does not say that no egress policy of namespace `devops` selects the component `roadmap-stage`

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
