# Proposal: #9624

## Why

The runner Job of `infra-plan` and `infra-apply` and the `infra-drift` Workflow run Ansible in `agent` with host key checks on, while the container starts with no `known_hosts` file and previously mounted Secret `devops/infra-ssh-key` read-only over `/home/devops/.ssh`. The first SSH connection therefore failed with `Host key verification failed`.

## What Changes

- Add `src/devops_cli/infra/host_keys.py` (`write_known_hosts`) to scan each in-service inventory host with `ssh-keyscan` bounded by `DEFAULT_INFRA_ANSIBLE_READ_TIMEOUT_SECONDS`, raise `InfraReadError` naming the host without writing `known_hosts` if any scan fails or prints no host key, keep existing lines of non-inventory hosts, replace stale lines of scanned hosts once, and write `known_hosts` with mode `0600`.
- Call `write_known_hosts` in `src/devops_cli/infra/plan.py` and `src/devops_cli/infra/apply.py` before Ansible runs.
- Update `src/devops_cli/k8s/cluster_job.py` (`_with_infra_key`) to give `agent` on infra rows a writable `emptyDir` volume `ssh-dir` at `/home/devops/.ssh` and mount key `id_ed25519` of Secret `infra-ssh-key` read-only via `subPath: id_ed25519` at `/home/devops/.ssh/id_ed25519`.
- Update `k8s/devops/workflowtemplate-infra-drift.yaml` with the same writable `ssh-dir` and `subPath: id_ed25519` layout.
- Update `k8s/devops/roadmap-service/admissionpolicy.yaml` to admit `ssh-dir` and the `infra-ssh-key` `subPath: id_ed25519` mount on `agent` of the infra rows only.
- Add `tests/infra/test_host_keys.py` and update infra command and job tests.

## Capabilities

- `roadmap-implement-runner`: give `agent` on infra rows a writable `/home/devops/.ssh` directory, mount `infra-ssh-key` as `subPath: id_ed25519`, admit both in `roadmap-service-jobs` on infra rows only, and scan inventory node host keys into `known_hosts` before Ansible runs.

## Impact

- Infra runner Jobs (`infra-plan`, `infra-apply`), `infra-drift` WorkflowTemplate, and `devops infra plan`/`apply` commands.
- Non-infra runner rows and `cronjob-runner.yaml` continue to hold no infra SSH volume or key.

## Feasibility

Confirmed in source: `src/devops_cli/k8s/cluster_job.py` attaches `infra-ssh-key` dynamically to `agent` on `INFRA_SSH_ROWS`, `k8s/devops/workflowtemplate-infra-drift.yaml` mounted it read-only at `/secrets/ssh`, and the runner image (`FROM devtools`) includes `/usr/bin/ssh-keyscan`.

## Existing Tool Considered

OpenSSH `ssh-keyscan` (`https://github.com/openssh/openssh-portable`) covers host-key gathering in `known_hosts` format. `src/devops_cli/infra/host_keys.py` supplies only what `ssh-keyscan` lacks: inventory host selection, the `DEFAULT_INFRA_ANSIBLE_READ_TIMEOUT_SECONDS` bound, non-empty key validation with `InfraReadError`, and atomic `0600` merging into `known_hosts`.
