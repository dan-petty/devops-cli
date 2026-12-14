## MODIFIED Requirements

### Requirement: Only the agent of an infra row mounts the infra SSH key
For the rows `infra-plan` and `infra-apply` only, `runner_job` SHALL add a writable `emptyDir` volume `ssh-dir` mounted at `/home/devops/.ssh` in `agent`, add Secret `infra-ssh-key` (`defaultMode` `0400`, `optional: true`) mounted read-only as `subPath: id_ed25519` at `/home/devops/.ssh/id_ed25519` in `agent`, and set `ANSIBLE_SSH_PRIVATE_KEY_FILE` to `/home/devops/.ssh/id_ed25519` on `agent`. CronJob `devops-cli-runner` and the Job of every other row SHALL hold none of these.

#### Scenario: The infra SSH key on the infra rows
- **WHEN** a test builds the Job of `infra_plan_unit` and of `infra_apply_unit` with `runner_job`
- **THEN** only the container `agent` mounts `ssh-dir` (`emptyDir`) at `/home/devops/.ssh` and volume `infra-ssh-key` (`defaultMode` `0400`, `optional: true`) read-only with `subPath: id_ed25519` at `/home/devops/.ssh/id_ed25519`, and only `agent` sets `ANSIBLE_SSH_PRIVATE_KEY_FILE`

#### Scenario: No key on another row
- **WHEN** a test builds the Job of a docs-audit, an implement, a fix-checks and a fix-conflict unit with `runner_job`, and `kubectl kustomize k8s/devops` renders CronJob `devops-cli-runner`
- **THEN** no volume, no mount and no variable of `ssh-dir` or `infra-ssh-key` is in the Job or in the CronJob

### Requirement: The policy admits the infra SSH key volume on agent of an infra row
The policy SHALL admit the `emptyDir` volume `ssh-dir` mounted at `/home/devops/.ssh` and the Secret volume `infra-ssh-key` mounted read-only with `subPath: id_ed25519` at `/home/devops/.ssh/id_ed25519` on `agent` only, and only on a Job whose pod component is `roadmap-infra-plan` or `roadmap-infra-apply`. It SHALL refuse either volume or mount on `prepare` or `publish`, on a Job of any other row, any other `subPath`, and any other Secret volume.

#### Scenario: The infra SSH key volume
- **WHEN** a Job of an infra row mounts `ssh-dir` at `/home/devops/.ssh` and Secret `infra-ssh-key` read-only with `subPath: id_ed25519` at `/home/devops/.ssh/id_ed25519` on `agent`
- **THEN** no rule refuses it, and a Job that mounts either on `prepare` or `publish`, a Job of another row that holds either volume or mount, or a mount with any other `subPath` is refused

## ADDED Requirements

### Requirement: The infra host-key scan writes known_hosts before Ansible
`devops infra plan` and `devops infra apply` SHALL scan each in-service inventory host with `ssh-keyscan` bounded by `DEFAULT_INFRA_ANSIBLE_READ_TIMEOUT_SECONDS`, keep lines of other hosts, replace stale lines of scanned hosts once, and write `known_hosts` with mode `0600` before Ansible runs. When `ssh-keyscan` fails or prints no host key for a host, the scan SHALL raise `InfraReadError` naming the host and write no `known_hosts` file.

#### Scenario: Scan writes host keys and fails on absent key
- **WHEN** `tests/infra/test_host_keys.py` runs `write_known_hosts` with a fake `ssh-keyscan` and runs `devops infra plan` and `devops infra apply`
- **THEN** `known_hosts` holds the scanned keys with mode `0600` before each Ansible run, preserves non-inventory hosts, and raises `InfraReadError` without writing a file when a host returns no key

### Requirement: The infra-drift Workflow has the same SSH mount
The `infra-drift` WorkflowTemplate SHALL mount writable `emptyDir` `ssh-dir` at `/home/devops/.ssh`, mount key `id_ed25519` of Secret `infra-ssh-key` read-only as `subPath: id_ed25519` at `/home/devops/.ssh/id_ed25519`, and set `ANSIBLE_SSH_PRIVATE_KEY_FILE` to `/home/devops/.ssh/id_ed25519`.

#### Scenario: The infra-drift WorkflowTemplate manifest is valid
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `tests/infra/test_host_keys.py` run
- **THEN** both pass and confirm the `ssh-dir` and `subPath: id_ed25519` mounts on `k8s/devops/workflowtemplate-infra-drift.yaml`
