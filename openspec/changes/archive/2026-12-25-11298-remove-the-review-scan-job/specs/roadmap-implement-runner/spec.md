## REMOVED Requirements

### Requirement: The runner image holds the scanners of a review
**Reason**: A review in a runner pod starts no scanner, so no step of a Job counts on Pluto, golangci-lint or Semgrep (ADR 0081, #11298).
**Migration**: The requirement "The runner tools table holds a scanner only for a step of the gate" replaces it.

### Requirement: The runner Job builder projects the brain private rules when configured
**Reason**: The requirement also named the scan Job, which is gone (#11298).
**Migration**: The requirement "The runner Job builder adds the brain private rules to volume config" replaces it.

## MODIFIED Requirements

### Requirement: The Service creates Jobs through a narrow Role
ServiceAccount `roadmap-service` SHALL be the account of the Service pod, and a RoleBinding SHALL bind a Role in namespace `devops` to this account only. The Role SHALL allow `get` on each CronJob that the Service builds Jobs from, by name, and the verbs in the scenario below, and nothing else. The Service pod SHALL mount a projected token with `expirationSeconds` 3600. The pods of Jobs SHALL keep no token.

#### Scenario: The manifests are read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops` and `kubectl -n devops get role,rolebinding,deployment/roadmap-service -o yaml` runs
- **THEN** the Role allows `create`, `delete`, `get`, `list` and `patch` on `jobs` and on `workflows` of `argoproj.io`, `get` on the four CronJobs of the runner, `get` on Deployment `roadmap-service`, `list` on `pods` and `get` on `pods/log`
- **AND** the RoleBinding names one subject, `roadmap-service` mounts a 3600-second projected token with `automountServiceAccountToken: false`, and Job CronJobs mount no token

#### Scenario: The Service reads each runner template
- **WHEN** `kubectl auth can-i get cronjobs.batch/<name> -n devops --as=system:serviceaccount:devops:roadmap-service` runs for `devops-cli-runner`, `devops-cli-runner-docs-audit`, `devops-cli-runner-fix-conflict` and `devops-cli-runner-infra-plan`
- **THEN** each answer is `yes`, and the answer for another CronJob is `no`

### Requirement: The policy pins the image and the account of a Job of the Service
The policy SHALL refuse a Job unless it has the init containers `prepare` and `agent` and the container `publish`, on a `CREATE` and on an `UPDATE`. The policy SHALL admit no other shape of a Job (ADR 0081). Each container SHALL run `ghcr.io/dan-petty/devops-cli/runner` or an image of that name with a tag or digest, and the pod SHALL use ServiceAccount `devops-cli` with no token.

#### Scenario: A Job with another image or account
- **WHEN** the Job from the template changes in one way: another repository, an image that only starts with the repository name, a second container, a third init container, another image of an init container, another ServiceAccount, or a token that mounts or is not set
- **THEN** the policy refuses the Job and names the rule

#### Scenario: The Job of the old template
- **WHEN** the policy checks a runner Job of one container `runner` that holds both keys
- **THEN** it refuses the `CREATE` and the `UPDATE`

#### Scenario: A Job with a part of another shape
- **WHEN** `tests/invariants/test_no_review_scan_job.py` evaluates the policy on a Job of one container that mounts claim `roadmap-service-home`, and on the Job from the template with that claim, ConfigMap `devops-cli-config-sandbox` as the first source of `config`, an `emptyDir` volume `tmp`, another `app.kubernetes.io/name`, another size or an unlisted variable
- **THEN** the policy refuses each Job

### Requirement: The policy refuses envFrom in each Job of the Service
The policy SHALL refuse a Job with `envFrom`, on a `CREATE` and on an `UPDATE`. A stage Job and a runner Job read their keys of Secret `devops-cli` with `valueFrom` (#6518), and no runner Job that the Service made with `envFrom` before #6518 is left in the cluster (#6691).

#### Scenario: A Job with envFrom
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs the policy against the Job from the template with `envFrom` of a ConfigMap, of another Secret or of Secret `devops-cli`, and against a stage Job with `envFrom` of Secret `devops-cli`
- **THEN** the policy refuses the `CREATE` and the `UPDATE` of each, with the message of the `envFrom` rule alone

### Requirement: Priority classes in k8s/devops
The repository SHALL define `PriorityClass` manifests `platform`, `service`, and `batch` in `k8s/devops/priorityclasses.yaml` ordered `platform` > `service` > `0` > `batch` with `preemptionPolicy: Never` on `batch`, set `priorityClassName: service` on Deployment `roadmap-service`, set `priorityClassName: batch` on CronJob `devops-cli-runner`, and set `podPriorityClassName: batch` on WorkflowTemplates `roadmap-stage` and `rag-ingest`.

#### Scenario: Kustomize build passes schemas and priority invariants
- **WHEN** `kubectl kustomize k8s/devops` is validated with `kubeconform`, `devops k8s lint k8s/devops`, and `tests/k8s/test_k8s_priority_classes.py`
- **THEN** all checks exit `0`

## ADDED Requirements

### Requirement: The runner tools table holds a scanner only for a step of the gate
Each binary of the analyzer table of the review SHALL be a decided program of the runner: an entry of `RUNNER_TOOLS` when a hook or a job of the gate runs it, and an entry of `NOT_IN_RUNNER` with the reason when none does. `NOT_IN_RUNNER` SHALL hold Bandit, Semgrep, Pluto and golangci-lint, because a review in a runner pod starts no scanner (ADR 0081).

#### Scenario: Each analyzer binary has a decision
- **WHEN** `test_a_scanner_of_a_review_is_a_runner_tool_only_for_a_step_of_the_gate` in `tests/roadmap/test_roadmap_runner_tools.py` reads `STATIC_ANALYZERS` and the two tables
- **THEN** each binary is in one of the two tables, and `NOT_IN_RUNNER` holds only `bandit`, `golangci-lint`, `pluto` and `semgrep` of them

### Requirement: The runner Job builder adds the brain private rules to volume config
The Service Job builder SHALL add a third projected ConfigMap source named `brain-private-rules` to volume `config` of a runner Job only when `roadmap.brain.private_rules_path` is set.

#### Scenario: Private rules path is set
- **WHEN** `uv run pytest tests/k8s/test_k8s_cluster_job.py -k brain_private_rules` builds a runner Job with `roadmap.brain.private_rules_path` set
- **THEN** the generated Job has the third source `brain-private-rules` in volume `config`, volume `config` mounts read-only at `/config` in each container so the file appears at the configured path under `/config`, and the admission policy admits the Job
