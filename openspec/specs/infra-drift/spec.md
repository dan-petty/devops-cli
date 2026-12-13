# infra-drift Specification

## Purpose

How `devops infra drift` detects divergence between declared configuration and live hosts of an infra repo, reports changed and unchecked tasks, manages an issue lifecycle in GitHub, and records metrics.

## Requirements

### Requirement: Drift exit codes
The command SHALL exit `0` with no drift or with drift unless `--detailed-exitcode` is passed, SHALL exit `2` with drift when `--detailed-exitcode` is passed, and SHALL exit `1` when a plan or clone fails.

#### Scenario: One host drifts
- **WHEN** a test runs `devops infra drift` on recorded plan events where one host has a changed task
- **THEN** the command exits `0` without `--detailed-exitcode`, exits `2` with `--detailed-exitcode`, and prints the host name and changed task

### Requirement: Drift host gauge
Each run SHALL set the gauge `devops_cli_infra_drift_hosts` with the label `repo` to the number of hosts with drift.

#### Scenario: Gauge with drift and with no drift
- **WHEN** a test runs the command on recorded plan events with two hosts in drift and then with none
- **THEN** the gauge sample for the repo reads 2 after the first run and 0 after the second

### Requirement: Run counter
Each run SHALL add one to `devops_cli_infra_runs_total` with the repo, the command `drift` and the result `ok`, `drift` or `failed`.

#### Scenario: Counter result with drift
- **WHEN** a test runs the command with drift and reads the counter samples from the registry
- **THEN** one sample has the labels `command=drift` and `result=drift` with the value 1

### Requirement: Drift issue
A run with drift SHALL open one issue in the infra repo, or update its open marker issue, with the hosts, the changed and unchecked tasks and the plan id.

#### Scenario: First run with drift
- **WHEN** a test runs the command with drift and an HTTP fake that records each request
- **THEN** the fake records one issue create whose body holds the marker, the host, the changed task, the unchecked task and the plan id

### Requirement: No write for the same drift
A run whose plan id equals the plan id in the marker issue SHALL send no write request.

#### Scenario: Second run with the same plan id
- **WHEN** a test runs the command twice on the same recorded plan events
- **THEN** the HTTP fake records no create, update or comment request on the second run

### Requirement: Close when drift clears
A run with no drift SHALL close the open marker issue of the infra repo.

#### Scenario: Drift clears
- **WHEN** a test runs the command with no drift and an open marker issue
- **THEN** the HTTP fake records one close request for that issue

### Requirement: Failed plan
A run whose plan ends `failed` SHALL exit 1 and SHALL write no issue.

#### Scenario: Plan fails
- **WHEN** a test runs the command on recorded plan events that end `failed`
- **THEN** the command exits 1 and the HTTP fake records no issue create or update

### Requirement: Dry run
`devops infra drift --dry-run` SHALL send no HTTP request.

#### Scenario: Dry run with drift
- **WHEN** a test runs the command with `--dry-run` on recorded plan events with drift
- **THEN** the HTTP fake records zero requests and the command exits 2

### Requirement: Access level gate
The command MUST refuse to run when the agent access level of the infra repo is below `plan`.

#### Scenario: Repo at level none
- **WHEN** a test sets the agent access level of the infra repo to `none` and runs the command
- **THEN** the command exits 1, prints the level and the required level, and the HTTP fake records no request

### Requirement: Task names in the report
The report SHALL name each changed task and each unchecked task of each host with drift.

#### Scenario: A task writes the kubelet config file
- **WHEN** a test runs the command on recorded plan events where the task that writes the kubelet config file is changed
- **THEN** the issue body names that task and the plan id

### Requirement: Playbook and commit
The command SHALL plan the playbook that `--playbook` names, `site.yaml` by default, at the head of the default branch of the infra repo.

#### Scenario: Explicit playbook
- **WHEN** a test runs the command with `--playbook harden.yaml` and a recorded head commit
- **THEN** the recorded plan call names `harden.yaml` and that commit

### Requirement: Live drift check on the homelab repo
The item MUST record a live run of `uv run devops infra drift dan-petty/homelab` in a PR comment with the exit code, the hosts with drift and the issue that the run opened or the fact that none was needed.

#### Scenario: Live run on dan-petty/homelab
- **WHEN** a person runs `uv run devops infra drift dan-petty/homelab` at the head of the default branch
- **THEN** the command exits 0 or 2, prints each host with drift, and names the issue that it opened or updated

### Requirement: Drift covers plan repos
The `devops infra drift --all` command SHALL run the drift of each repo in `infra.repos` whose agent access level is `plan` or higher, and SHALL run no drift for a repo at `none`.

#### Scenario: Plan repo drifts and none repo does not
- **WHEN** `uv run pytest tests/infra/test_infra_drift_all.py -q` runs with a settings fixture that holds one repo at `plan` and one at `none`
- **THEN** the command runs the drift once for the `plan` repo and no time for the `none` repo

### Requirement: Drift CronWorkflow is daily
The `infra-drift` CronWorkflow SHALL run the `infra-drift` WorkflowTemplate once a day. It SHALL hold its cron expression in the list `spec.schedules` and SHALL NOT set `spec.schedule`, which the Argo Workflows controller v4 refuses with `SpecError`.

#### Scenario: Daily CronWorkflow passes the Kubernetes check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the command prints `k8s: <N> cases, 0 failed`

#### Scenario: The render holds the plural schedules
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** CronWorkflow `infra-drift` holds `schedules: ["0 6 * * *"]` and no `schedule`

#### Scenario: A Workflow of the CronWorkflow succeeds
- **WHEN** a person runs `kubectl -n devops get workflow -l workflows.argoproj.io/cron-workflow=infra-drift -o jsonpath='{.items[*].status.phase}'` after Argo CD syncs Application `devops` and one Workflow of `cronwf/infra-drift` ends
- **THEN** the command prints `Succeeded`

### Requirement: Drift pod is a job pod with the key Secret
The `infra-drift` pod template SHALL carry the `app.kubernetes.io/name: devops-cli-job` label, SHALL run the runner image, and SHALL mount the SSH key Secret read-only as its only SSH credential.

#### Scenario: Rendered drift pod passes the Kubernetes check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the command prints `k8s: <N> cases, 0 failed`

### Requirement: Runner image holds the Ansible runner
The runner image SHALL hold `ansible-runner`, and `RUNNER_TOOLS` SHALL name it with a `job:` reason.

#### Scenario: Runner tools name the Ansible runner
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_runner_tools.py -q` runs
- **THEN** `ansible-runner` is in `RUNNER_TOOLS` with a `job:` reason

### Requirement: Drift egress is SSH to node CIDRs only
The `infra-ssh-egress` NetworkPolicy SHALL admit TCP 22 egress from the drift pods (component `infra`) only to the configured node CIDRs. The `runner-infra-ssh-egress` NetworkPolicy SHALL admit TCP 22 egress from the runner pods of the rows `infra-plan` and `infra-apply` (label `roadmap.devops-cli/egress: infra-ssh`) only to the same node CIDRs.

#### Scenario: Rendered policy passes the Kubernetes check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the command prints `k8s: <N> cases, 0 failed`

### Requirement: Drift WorkflowTemplate holds one mutex and the executor account
The `infra-drift` WorkflowTemplate SHALL hold its mutex `infra-drift` in the list `spec.synchronization.mutexes`, and SHALL NOT set `mutex` or `semaphore`. It SHALL set `spec.executor.serviceAccountName: argo-executor`, so the executor writes the task results with its own token. The pod SHALL keep the account `devops-cli`, which mounts no token.

#### Scenario: The WorkflowTemplate passes the Kubernetes check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the command prints `k8s: <N> cases, 0 failed`

#### Scenario: The render holds the mutexes and the executor account
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** WorkflowTemplate `infra-drift` holds `synchronization.mutexes: [{name: infra-drift}]`, `executor.serviceAccountName: argo-executor` and `serviceAccountName: devops-cli`, and no `synchronization.mutex`

### Requirement: Active settings reach the renderer
`render_active_devops_configmap` SHALL pass the `infra.repos` entries of the active settings to `render_devops_configmap_content`.

#### Scenario: Deploy-stack render holds the infra repos
- **WHEN** the settings hold one infra repo at `agent_access: full` and `render_active_devops_configmap` renders `k8s/devops/configmap.yaml`
- **THEN** the rendered `devops-cli.yaml` holds an `infra.repos` list with that repo name and access level

### Requirement: The renderer writes the infra section
The renderer SHALL replace the `infra.repos` list of the template with the entries passed by the caller.

#### Scenario: The template's own repo name leaves the render
- **WHEN** the template's config holds `infra.repos` with `example/one` and the caller passes `example/two` at `agent_access: plan`
- **THEN** the rendered config holds `example/two` at `plan`, holds no `example/one`, and validates against `Settings`

### Requirement: A template with no infra section
The renderer MUST render a template whose config holds no `infra` section when the settings hold no infra repo.

#### Scenario: A cluster with no infra repo renders
- **WHEN** the settings hold no `infra.repos` entry and the template holds no `infra` section
- **THEN** the rendered `devops-cli.yaml` holds no `infra` key and validates against `Settings`

### Requirement: Drift exit code with no eligible repo
`run_drift_all` SHALL return exit code `1` when no entry of `infra.repos` has `agent_access` of `plan` or higher.

#### Scenario: No eligible infra repo
- **WHEN** `devops infra drift --all` runs with empty `infra.repos` or every entry at `agent_access: none`
- **THEN** the command exits `1` and prints `No repo in infra.repos has agent access level plan or higher.`

### Requirement: Shallow clone on missing checkout in drift --all
When an eligible `infra.repos` entry has no checkout directory, `devops infra drift --all` SHALL shallow-clone `https://github.com/<owner>/<name>.git` with `git clone --depth 1` inside `repo_scope(repo)`, and on clone failure SHALL print the repo and git error, check remaining repos, and exit `1`.

#### Scenario: Missing checkout is shallow-cloned before plan
- **WHEN** `devops infra drift --all` runs with one `plan` repo whose checkout folder is absent
- **THEN** `git clone --depth 1` runs once into its checkout path and the drift plan executes

#### Scenario: Failed clone continues to next repository
- **WHEN** `devops infra drift --all` runs with two eligible repos and the first clone fails
- **THEN** the second repo drift still runs, output includes the first repo and error, and the command exits `1`
