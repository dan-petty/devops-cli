# Spec Delta

## MODIFIED Requirements

### Requirement: The SSH check
With `--ping`, the command SHALL run one `ansible-runner` ad-hoc `ansible.builtin.stat` of `/run/reboot-required` on the hosts in service, with the inventory of the profile, a connection bound of 10 s, no `become`, the SSH key when it exists and host key checks on. Each host in service SHALL show `reachable` with whether a reboot waits, `unreachable` or `failed` with the reason, or `no answer`.

#### Scenario: An agent on a repo at plan
- **WHEN** an agent runs the command with `--ping` on a repo at `plan`, and node-1 has `/run/reboot-required`
- **THEN** node-1 shows `reachable` and a reboot that waits, and each host in `offline` has no check

#### Scenario: The key of the runner Job
- **WHEN** `ANSIBLE_SSH_PRIVATE_KEY_FILE` names a file and an agent runs the command with `--ping`
- **THEN** the ad-hoc run uses that file as its key, and no key of `ssh.key_dir` is read

#### Scenario: The key of `devops ssh`
- **WHEN** `ANSIBLE_SSH_PRIVATE_KEY_FILE` is not set and an agent runs the command with `--ping`
- **THEN** the ad-hoc run uses the newest key of `ssh.key_dir` that `devops ssh` makes
