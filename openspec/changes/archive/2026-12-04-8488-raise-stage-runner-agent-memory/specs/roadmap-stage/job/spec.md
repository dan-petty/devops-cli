## MODIFIED Requirements

### Requirement: The stage CronJob is the template of a stage Job
The manifests SHALL hold a suspended CronJob `roadmap-stage` in namespace `devops` whose init containers `prepare` and `agent` and container `publish` run the runner image `ghcr.io/dan-petty/devops-cli/runner` with ServiceAccount `devops-cli`, no token and no `envFrom`, with the App key and the cache password only in `prepare` and `publish` and the model key only in `agent`.

#### Scenario: The rendered template
- **WHEN** the gate check renders `k8s/devops` with kustomize.
- **THEN** CronJob `roadmap-stage` names the image `ghcr.io/dan-petty/devops-cli/runner` with no tag, holds the keys `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` and `DEVOPS_CLI_VALKEY_PASSWORD` in `prepare` and `publish` and `DEVOPS_CLI_AI_API_KEY` in `agent` through `secretKeyRef` and no MCP token, `terminationGracePeriodSeconds: 120`, 250m CPU and 12Gi requested and 1 CPU and 16Gi as limits for `agent`, 250m CPU and 512Mi requested and 1 CPU and 2Gi as limits for `prepare` and `publish`, `activeDeadlineSeconds: 10800`, `backoffLimit: 2`, a `podFailurePolicy` that ignores `DisruptionTarget` and fails the Job on each exit code but 75, the telemetry name `roadmap-stage` and the pod labels `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: roadmap-stage`.

#### Scenario: The digest of the runner image
- **WHEN** `kubectl kustomize` renders a kustomization over `k8s/devops` with the kustomize image entry `ghcr.io/dan-petty/devops-cli/runner`, `newTag: latest` and a digest, as Image Updater writes it into Application `devops`.
- **THEN** each container of CronJob `roadmap-stage` names that tag and digest, as each container of CronJob `devops-cli-runner` does.
