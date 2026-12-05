## MODIFIED Requirements

### Requirement: The runner Job knows it is a runner and holds a home volume
Each container of CronJob `devops-cli-runner` SHALL set `DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER` to `true`, mount ConfigMap `devops-cli-config` read-only and an `emptyDir` of its own as its home and as `/tmp`, and use no `envFrom`. Only `prepare` and `publish` SHALL take `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, and only `agent` `DEVOPS_CLI_AI_API_KEY`. The `ephemeral-storage` limit of `agent` SHALL cover every volume.

#### Scenario: The variable
- **WHEN** a test reads the rendered `k8s/devops` kustomization
- **THEN** each volume has a `sizeLimit`, each runner container sets `DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER`, and the pod of `roadmap-service` does not

#### Scenario: The keys of the Secret
- **WHEN** `kubectl kustomize k8s/devops` renders CronJob `devops-cli-runner`, and `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` builds the implement Job and the fix-checks Job of the Service from it
- **THEN** no container has `envFrom`, `prepare` and `publish` take only `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, and `agent` takes only `DEVOPS_CLI_AI_API_KEY`

### Requirement: Public HTTPS excludes the non-public ranges
The public HTTPS rule of `devops-default-perimeter-egress` SHALL exclude the private ranges, the shared address space `100.64.0.0/10`, the link-local range `169.254.0.0/16`, `169.254.169.254/32`, `192.0.0.0/24` and `198.18.0.0/15`.

#### Scenario: The policy is read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders Application `devops`, and a person reads NetworkPolicy `devops-default-perimeter-egress` of the render
- **THEN** the `except` list of the port 443 rule holds exactly those ranges

### Requirement: The policy pins the secrets, the volumes and the host of a Job of the Service
The policy SHALL refuse a Job unless each `env` entry with `valueFrom` reads `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, `DEVOPS_CLI_AI_API_KEY` or `DEVOPS_CLI_VALKEY_PASSWORD` of Secret `devops-cli` through `secretKeyRef` in the variable of its name, on the three containers the model key only in `agent` and the App key and the password of the cache only elsewhere, the volumes are those of the template, and the pod sets no `hostNetwork`, `hostPID` or `hostIPC`.

#### Scenario: A Job with another source or volume
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` changes the Job from the template in one way: an `env` with `valueFrom` from another Secret, a fourth key of Secret `devops-cli` such as `DEVOPS_CLI_QDRANT_API_KEY` or `DEVOPS_CLI_MCP_IMPLEMENT_TOKEN`, the App key or the password of the cache in `agent`, the model key in `prepare` or `publish`, a `hostPath` volume, a Secret volume, a ConfigMap volume of another name, `hostNetwork`, `hostPID` or `hostIPC`
- **THEN** the policy refuses the Job and names the rule

#### Scenario: The keys of the template
- **WHEN** a person creates the Job from the template as the Service with `kubectl --as=system:serviceaccount:devops:roadmap-service create --dry-run=server`
- **THEN** the policy admits the Job with the key of each container in `secretKeyRef`

### Requirement: The policy refuses envFrom in each Job of the Service
The policy SHALL refuse a Job with `envFrom`, on a `CREATE` and on an `UPDATE`. A stage Job and a runner Job read their keys of Secret `devops-cli` with `valueFrom` (#6518), and no runner Job that the Service made with `envFrom` before #6518 is left in the cluster (#6691).

#### Scenario: A Job with envFrom
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs the policy against the Job from the template with `envFrom` of a ConfigMap, of another Secret or of Secret `devops-cli`, and against a stage Job and a planner run Job with `envFrom` of Secret `devops-cli`
- **THEN** the policy refuses the `CREATE` and the `UPDATE` of each, with the message of the `envFrom` rule alone

### Requirement: The runner tools table names each tool that the gate and the hooks need
`RUNNER_TOOLS` in `devops_cli.roadmap.runner_tools` SHALL list each program that a runner Job needs, its source (the base system, the devtools image, the project or the venv of the checkout), why it is there, and the command that proves it runs. `NOT_IN_RUNNER` SHALL name each program that the Job does not count on, with the reason. The module SHALL hold no tool version: the devtools image and `uv.lock` give them.

#### Scenario: A source of the gate needs a program that is in neither table
- **WHEN** a program of a hook of `.pre-commit-config.yaml`, of a required job of `ci.yml` or of a live-marked test is in neither `RUNNER_TOOLS` nor `NOT_IN_RUNNER`
- **THEN** a test fails and names the program

#### Scenario: A Dockerfile pin bump changes no runner code
- **WHEN** a pull request moves the tag and the digest of the devtools image in `Dockerfile`
- **THEN** it changes no line of `src/devops_cli/roadmap/runner_tools.py`, because `RUNNER_TOOLS` holds no version

### Requirement: Forward a usage error of the agent run
The agent run SHALL forward each valid usage-error ledger record from its scratch `home` to the job telemetry (`cli_usage_error` log record and `devops_cli_usage_error_total` counter) with the caller `agent` and the agent tool `devops_implement`. It SHALL drain the ledger once when the run ends, also when the run fails, reading only complete newline-terminated lines from a byte offset.

#### Scenario: Wrong devops form in the shell of the agent
- **WHEN** the shell of the agent records a `devops docs constructz` usage error in the ledger under the scratch `home`, and the run ends
- **THEN** the job telemetry receives one `cli_usage_error` log record with `usage.caller="agent"`, `usage.agent_tool="devops_implement"`, and `usage.kind="unknown_command"`, and one `devops_cli_usage_error_total` increment

#### Scenario: A partial line
- **WHEN** the ledger holds one complete line and one line with no newline at the end of the run
- **THEN** the drain emits the complete line and leaves the partial line
