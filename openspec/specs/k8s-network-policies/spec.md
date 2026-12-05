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
The stack SHALL hold a NetworkPolicy that selects the pod label `app.kubernetes.io/name: devops-cli-planner-run`, sets `policyTypes: [Egress]` and holds no egress rule. The default perimeter NetworkPolicies `devops-default-perimeter-ingress` and `devops-default-perimeter-egress` SHALL exclude `devops-cli-planner-run` from their pod selectors so that the planner run pod reaches no network.

#### Scenario: The egress rules of the planner run Job pod
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders `k8s/devops`
- **THEN** the check passes only when the planner policy is the one NetworkPolicy that selects the pod of CronJob `devops-cli-planner-run`, and that policy holds `Egress` and no egress rule

#### Scenario: A pod with the planner label reaches no address
- **WHEN** a throwaway pod with the label `app.kubernetes.io/name: devops-cli-planner-run` in namespace `devops` runs `nc -w 3 <CoreDNS Service address> 53`, started with `kubectl run --rm -i --restart=Never`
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
The policy `browser-check-client` in `k8s/devops/networkpolicy-research.yaml` SHALL admit TCP 3000 to namespace `research` from the pods of namespace `devops` with the label `app.kubernetes.io/name: devops-cli-job`, and the ingress policy of the browser server SHALL stay the control of that port.

#### Scenario: The kube-linter row accepts the policy
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the policy file
- **THEN** the check exits 0

### Requirement: The cluster document names what a cluster Job reaches
`docs/CLUSTER.md` SHALL name the services that a cluster Job reaches and the ones that it does not: Qdrant on TCP 6333 for each Job but the planner run Job, Prometheus on TCP 9090 for the pod of CronJob `openrouter-reconcile`, Loki only through an egress rule, today the grade-check pods, Grafana and Argo CD for no Job, and a repository checkout in the planner run Job alone.

#### Scenario: The wrong sentence is gone
- **WHEN** `git grep -n "Commands that need Qdrant" docs/CLUSTER.md` runs
- **THEN** it prints nothing and exits non-zero

#### Scenario: The docs check passes
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` runs on the corrected `docs/CLUSTER.md`
- **THEN** the hook exits 0, and each setting key and each flag that the sentence names is one that the code declares
