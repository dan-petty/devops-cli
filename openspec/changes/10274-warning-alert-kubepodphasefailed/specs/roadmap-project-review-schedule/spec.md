## MODIFIED Requirements

### Requirement: Project review WorkflowTemplate and CronWorkflow
`k8s/devops/` SHALL declare WorkflowTemplate `project-review` (`activeDeadlineSeconds: 1800`, `podGC.strategy: OnPodCompletion`, `ttlStrategy`, mutex `project-review`, Service image, `devops-cli` and `object-store-devops` credentials, `DEVOPS_CLI_STORE_S3_ENDPOINT`, `DEVOPS_CLI_PROMETHEUS_URL` on both templates, `automountServiceAccountToken: false`, `window` and `repo` parameters) and CronWorkflow `project-review` (`7 * * * *` UTC, `Forbid`), listed in `k8s/devops/kustomization.yaml`.

#### Scenario: WorkflowTemplate and CronWorkflow validate
- **WHEN** `argo-lint`, `kube-linter`, and `kubeconform` run on `k8s/devops`
- **THEN** all checks exit 0 and both `due-review` and `version-review` set `DEVOPS_CLI_PROMETHEUS_URL`

#### Scenario: Pod GC removes each completed pod
- **WHEN** Argo CD syncs Application `devops` and an agent runs `kubectl get workflowtemplate project-review -n devops -o jsonpath='{.spec.podGC.strategy}'` from 1 minute after the release to 24 hours after the release
- **THEN** the command prints `OnPodCompletion`
