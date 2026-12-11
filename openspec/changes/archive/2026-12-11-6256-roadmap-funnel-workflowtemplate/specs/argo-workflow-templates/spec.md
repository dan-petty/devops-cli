## ADDED Requirements

### Requirement: Roadmap funnel WorkflowTemplate and Loki egress policy
`k8s/devops/` SHALL declare `WorkflowTemplate` `roadmap-funnel` (component `roadmap-funnel`, `activeDeadlineSeconds`, `ttlStrategy`, `podGC`, `serviceAccountName: devops-cli`, `envFrom` `devops-cli`, `since` and `repo` parameters running `devops roadmap eval funnel --since <since> --repo <repo> --json`) and `NetworkPolicy` `roadmap-funnel-loki-egress` admitting `app.kubernetes.io/component: roadmap-funnel` to namespace `logging` on TCP 3100, both listed in `k8s/devops/kustomization.yaml`.

#### Scenario: Manifest validation passes
- **WHEN** `argo-lint`, `kubeconform`, and `kube-linter` run on `k8s/devops`
- **THEN** all checks exit 0

### Requirement: Pending an agent after the deploy
After the deploy, an agent SHALL submit a Workflow from `WorkflowTemplate` `roadmap-funnel` for the earliest Monday 28-day window within Loki retention and SHALL post one comment on `#5494` with `n`, each step share and Wilson 95% interval, each staged plan's `tokens` and `cost_usd_micros`, and each cohort that has token data.

#### Scenario: Funnel Workflow completes and base comment is posted
- **WHEN** the submitted `roadmap-funnel` Workflow exits 0 and prints the JSON funnel report
- **THEN** the agent posts the Phase 0 base comment on `#5494` and a second agent verifies the numbers against the JSON output
