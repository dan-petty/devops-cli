## MODIFIED Requirements

### Requirement: The stage CronJob is the template of a stage Job
The manifests SHALL hold a suspended CronJob `roadmap-stage` in namespace `devops` whose init containers `prepare` and `agent` and container `publish` run the runner image `ghcr.io/dan-petty/devops-cli/runner` with ServiceAccount `devops-cli`, no token and no `envFrom`, with the App key and the cache password only in `prepare` and `publish` and the model key only in `agent`.

#### Scenario: The rendered template
- **WHEN** the gate check renders `k8s/devops` with kustomize.
- **THEN** CronJob `roadmap-stage` names the image `ghcr.io/dan-petty/devops-cli/runner` with no tag, holds the keys `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` and `DEVOPS_CLI_VALKEY_PASSWORD` in `prepare` and `publish` and `DEVOPS_CLI_AI_API_KEY` in `agent` through `secretKeyRef` and no MCP token, `terminationGracePeriodSeconds: 120`, 250m CPU and 1Gi requested and 1 CPU and 2Gi as limits for `agent`, 250m CPU and 512Mi requested and 1 CPU and 2Gi as limits for `prepare` and `publish`, `activeDeadlineSeconds: 10800`, `backoffLimit: 2`, a `podFailurePolicy` that ignores `DisruptionTarget` and fails the Job on each exit code but 75, the telemetry name `roadmap-stage` and the pod labels `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: roadmap-stage`.

#### Scenario: The digest of the runner image
- **WHEN** `kubectl kustomize` renders a kustomization over `k8s/devops` with the kustomize image entry `ghcr.io/dan-petty/devops-cli/runner`, `newTag: latest` and a digest, as Image Updater writes it into Application `devops`.
- **THEN** each container of CronJob `roadmap-stage` names that tag and digest, as each container of CronJob `devops-cli-runner` does.

### Requirement: The stage Job has a name and labels of its item
`stage_job_name` SHALL give the unit name of the row `stage` for the repository, the item and the plan key, with at most 63 characters, and the same inputs SHALL give the same name. The Job and its pod SHALL carry the component, owner, repository and item labels of ADR 0022.

#### Scenario: The Job of an item
- **WHEN** `build_job` makes the Job of item 42 from the stage template.
- **THEN** each of the containers `prepare`, `agent` and `publish` gets the args with its own `--phase` and `--work /run/roadmap`, the Job and the pod carry the four labels, and the name is the same for the same plan key and differs for another key or item.

### Requirement: The grades and the counter read the stage Jobs
The job grade report and the panels of the job grades SHALL read the result lines of the Service, of the stage Job pods and of the fix-plan Job pods, and no runner pod. The Service SHALL count each stage Job in `devops_cli_service_stage_jobs_total` by `repo`, `result` and `class`.

#### Scenario: The selector of the grades
- **WHEN** the report plans its queries
- **THEN** each query selects the containers `service`, `stage`, `fix-plan`, `prepare` and `publish` of the namespace `devops`

## ADDED Requirements

### Requirement: The stage Job holds the App key apart from the agent
The policy SHALL admit the App key and the cache password of a stage Job only in the containers `prepare` and `publish`, and the model key only in the container `agent`, and SHALL refuse a stage Job that mounts the state volume in `agent`.

#### Scenario: A stage Job with the App key on agent
- **WHEN** a stage Job of the three containers sets `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` in `agent`
- **THEN** the policy refuses the Job

#### Scenario: A stage Job with the model key on publish
- **WHEN** a stage Job of the three containers sets `DEVOPS_CLI_AI_API_KEY` in `publish`
- **THEN** the policy refuses the Job
