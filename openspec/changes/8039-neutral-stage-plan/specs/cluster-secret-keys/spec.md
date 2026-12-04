## REMOVED Requirements

### Requirement: Cluster Secrets section names the live check
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

## ADDED Requirements

### Requirement: Cluster Secrets section names the dry-run check
The Cluster Secrets section of `k8s/README.md` SHALL name `devops k8s push-secrets --only <namespace>/<name> --plan` and its `unchanged` result as a step before the merge.

#### Scenario: Cluster Secrets section names the dry-run check
- **WHEN** The documentation test reads the Cluster Secrets section of `k8s/README.md`.
- **THEN** The section contains the command and states to merge only when the plan shows `unchanged`.
