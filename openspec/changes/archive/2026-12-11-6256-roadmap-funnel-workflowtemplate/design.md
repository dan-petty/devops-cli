# Design: #6256

## Architecture

- `k8s/devops/workflowtemplate-roadmap-funnel.yaml`: Argo `WorkflowTemplate` named `roadmap-funnel` in namespace `devops`, following `workflowtemplate-grade-check.yaml` (`activeDeadlineSeconds: 1800`, `ttlStrategy.secondsAfterCompletion: 3600`, `podGC.strategy: OnWorkflowSuccess`, `synchronization.mutexes`, `serviceAccountName: devops-cli`, `executor.serviceAccountName: argo-executor`, `runAsNonRoot: true`, `readOnlyRootFilesystem: true`, `envFrom: secretRef devops-cli`). Takes workflow parameters `since` and `repo` (default `dan-petty/devops-cli`) and executes `devops roadmap eval funnel --since {{workflow.parameters.since}} --repo {{workflow.parameters.repo}} --json`.
- `k8s/devops/networkpolicy-roadmap-funnel.yaml`: `NetworkPolicy` `roadmap-funnel-loki-egress` selecting `app.kubernetes.io/component: roadmap-funnel` and allowing egress to `logging` on TCP 3100.
- `k8s/devops/kustomization.yaml`: lists both files so `deploy-stack` and Argo CD deploy them.
