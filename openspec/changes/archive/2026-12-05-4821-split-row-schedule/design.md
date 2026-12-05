# Design

## Decisions
- Mirror `workflowtemplate-roadmap-resolve.yaml` and `cronworkflow-roadmap-resolve.yaml` for container security context, ConfigMap projection, `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor`, and `podGC`/`ttlStrategy`.
- Pin `--plan --limit 2` directly in container args matching `roadmap-resolve` because no `roadmap.split.mode` setting exists yet (`#8629`).
- Place `mutexes: [{name: split}]` and `semaphores: [{configMapKeyRef: {name: roadmap-limits, key: steward}}]` on `WorkflowTemplate/roadmap-split` and `concurrencyPolicy: Forbid` on `CronWorkflow/roadmap-split`.
- Mount `DEVOPS_CLI_AI_API_KEY` and `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` only via `secretKeyRef` on `Secret/devops-cli`.
- Omit a repository git clone init/sidecar step because `run_split` ignores its `source` argument (`_ = source`).

## Rejected alternatives
- **Schedule `roadmap-group` together**: `#4813` closed as not planned and no `group` command exists (`#8628` tracks group separately).
- **Add `roadmap.split.mode` ConfigMap setting**: deferred to `#8629`.
- **Add a clone step**: adds pod startup cost with no code reading the clone.
