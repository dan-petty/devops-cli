## REMOVED Requirements

### Requirement: The planner run Job denies all egress
**Reason**: No code started the scan Job, and ADR 0081 removes its parts (#11298).
**Migration**: None. The default perimeter selects each pod of a Job of the Service.

## MODIFIED Requirements

### Requirement: The cluster document names what a cluster Job reaches
`docs/CLUSTER.md` SHALL name the services that a cluster Job reaches and the ones that it does not: Qdrant on TCP 6333 for each Job, Prometheus on TCP 9090 for the pod of CronJob `openrouter-reconcile`, Alertmanager on TCP 9093 for the pods of WorkflowTemplate `roadmap-stage`, Loki only through an egress rule, today the grade-check and outcome-fit pods, and Grafana and Argo CD for no Job.

#### Scenario: The wrong sentence is gone
- **WHEN** `git grep -n "Commands that need Qdrant" docs/CLUSTER.md` runs
- **THEN** it prints nothing and exits non-zero

#### Scenario: The docs check passes
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` runs on the corrected `docs/CLUSTER.md`
- **THEN** the hook exits 0, and each setting key and each flag that the sentence names is one that the code declares

#### Scenario: The stage network bullet names Alertmanager
- **WHEN** a person reads the Network bullet of the Stage Jobs section of `docs/CLUSTER.md`
- **THEN** the bullet names the egress of `roadmap-stage-alertmanager-egress` to Alertmanager on TCP 9093 and does not say that no egress policy of namespace `devops` selects the component `roadmap-stage`
