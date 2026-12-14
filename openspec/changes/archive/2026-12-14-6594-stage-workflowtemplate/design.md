# Design: #6594

## Decisions

1. **WorkflowTemplate replaces suspended CronJob**: `k8s/devops/workflowtemplate-stage.yaml` defines `WorkflowTemplate` `roadmap-stage` with `prepare` and `agent` initContainers and `publish` main container. Parameters supply `repo`, `repository`, `owner`, `name`, `lock`, `item`, `deadline`, `branch`, and `worktree`; the template fixes the image, volumes, securityContext, ServiceAccount (`devops-cli`), and executor (`argo-executor`).
2. **Exit code replay for Argo retryStrategy**: Because Argo Workflows evaluates `retryStrategy.expression` (`asInt(lastRetry.exitCode) == 75`) on the `main` container (`publish`), `prepare` records early non-success endings in the state file and exits 0 so `publish` runs and replays exit code 75 or 1.
3. **Admission boundary simplification**: `roadmap-service-workflows` (#6592) restricts Service-created Workflows to `workflowTemplateRef` (`roadmap-*`) and `arguments`. `roadmap-service-jobs` removes all stage-specific CEL rules and refuses `app.kubernetes.io/component: roadmap-stage` on any batch Job.
4. **Dry-run probe for Workflows**: `ClusterJobs.create_workflow` accepts `dry_run: bool = False` and raises `ClusterJobRefusedError` on HTTP 403/422. `job_probe.py` sends a dry-run stage Workflow create via `stage_workflow` and reads only CronJob `devops-cli-runner` once for the six runner kinds.
5. **CLI run-job scope**: `devops k8s run-job` removes the `stage` template option; manual cluster runs submit `workflowtemplate/roadmap-stage` directly or run `devops roadmap stage` locally.
