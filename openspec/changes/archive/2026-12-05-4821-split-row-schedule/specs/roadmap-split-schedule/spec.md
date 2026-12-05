## ADDED Requirements

### Requirement: Split objects render and pass cluster validation
The kustomize render of `k8s/devops` SHALL hold `WorkflowTemplate/roadmap-split` and `CronWorkflow/roadmap-split`, passing `devops k8s lint`, `kubeconform`, and server-side dry run.

#### Scenario: Render and validation pass
- **WHEN** `kubectl kustomize k8s/devops`, `uv run devops k8s lint k8s/devops`, `uv run pre-commit run kubeconform --hook-stage manual --all-files`, and `kubectl kustomize k8s/devops | kubectl apply --dry-run=server -f -` run
- **THEN** every command exits 0 and renders both `roadmap-split` resources cleanly

### Requirement: Split schedule, synchronization, deadline, retry, and plan args
`CronWorkflow/roadmap-split` SHALL set `schedules: ["30 */6 * * *"]`, `timezone: UTC`, and `concurrencyPolicy: Forbid`; `WorkflowTemplate/roadmap-split` SHALL set mutex `split`, semaphore `roadmap-limits/steward`, `activeDeadlineSeconds: 3000`, `podGC.strategy: OnWorkflowSuccess`, `ttlStrategy.secondsAfterCompletion: 3600`, retry `asInt(lastRetry.exitCode) == 75`, ConfigMap `devops-cli-config` mounted at `/config`, `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor`, four ADR 0022 pod labels, args `["roadmap", "split", "--plan", "--limit", "2"]`, and only `DEVOPS_CLI_AI_API_KEY` and `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` secret keys.

#### Scenario: Split template and cron match requirements
- **WHEN** `uv run pytest tests/commands/k8s/test_k8s_devops_stack.py` inspects `workflowtemplate-roadmap-split.yaml` and `cronworkflow-roadmap-split.yaml`
- **THEN** every required field, label, secret key, and plan-mode argument matches
