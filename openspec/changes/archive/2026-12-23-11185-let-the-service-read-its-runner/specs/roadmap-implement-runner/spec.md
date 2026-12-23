## MODIFIED Requirements

### Requirement: The Service creates Jobs through a narrow Role
ServiceAccount `roadmap-service` SHALL be the account of the Service pod, and a RoleBinding SHALL bind a Role in namespace `devops` to this account only. The Role SHALL allow `get` on each CronJob that the Service builds Jobs from, by name, and the verbs in the scenario below, and nothing else. The Service pod SHALL mount a projected token with `expirationSeconds` 3600. The pods of Jobs SHALL keep no token.

#### Scenario: The manifests are read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops` and `kubectl -n devops get role,rolebinding,deployment/roadmap-service -o yaml` runs
- **THEN** the Role allows `create`, `delete`, `get`, `list` and `patch` on `jobs` and on `workflows` of `argoproj.io`, `get` on the five CronJobs, `get` on Deployment `roadmap-service`, `list` on `pods` and `get` on `pods/log`
- **AND** the RoleBinding names one subject, `roadmap-service` mounts a 3600-second projected token with `automountServiceAccountToken: false`, and Job CronJobs mount no token

#### Scenario: The Service reads each runner template
- **WHEN** `kubectl auth can-i get cronjobs.batch/<name> -n devops --as=system:serviceaccount:devops:roadmap-service` runs for `devops-cli-runner`, `devops-cli-runner-docs-audit`, `devops-cli-runner-fix-conflict`, `devops-cli-runner-infra-plan` and `devops-cli-scan-run`
- **THEN** each answer is `yes`, and the answer for another CronJob is `no`
