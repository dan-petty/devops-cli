## MODIFIED Requirements

### Requirement: A suspended CronJob holds the planner run pod
The devops stack SHALL hold the suspended CronJob `devops-cli-planner-run` with the pod of the planner run Job.

#### Scenario: The CronJob is read from the stack
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops/roadmap-service/`
- **THEN** CronJob `devops-cli-planner-run` sets `suspend: true`, `backoffLimit: 0`, `restartPolicy: Never`, `activeDeadlineSeconds: 120` and `ttlSecondsAfterFinished`

### Requirement: The pod runs as UID 1000 with no privilege
The pod SHALL set `runAsNonRoot: true`, `runAsUser: 1000`, `runAsGroup: 1000` and `seccompProfile: RuntimeDefault`, and the container SHALL set `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true` and drop every capability.

#### Scenario: The security context of the pod and of the container
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops/roadmap-service/`
- **THEN** the CronJob pod and container hold each non-root, read-only, seccomp, and capability-drop field

### Requirement: The run Job caps CPU and memory
The container SHALL request and limit 1 CPU and 2Gi of memory, and the Job SHALL set a deadline of 120 seconds.

#### Scenario: The resources and the deadline
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops/roadmap-service/`
- **THEN** both the request and limit are 1 CPU and 2Gi and the deadline is 120 seconds
