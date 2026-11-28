## MODIFIED Requirements

### Requirement: The plan of each host comes from the job events
The command SHALL read the host order from `ansible-playbook --list-hosts` with the playbook, each inventory source, `--limit`, and `--tags`, and SHALL read `artifacts/<ident>/job_events/*.json` in counter order to give, for each host in play order: the changed tasks with their name, their path from the repo root, and their action; the unchecked tasks; the failed tasks that the task does not ignore, and an unreachable host; and the disruptive classes of the changes. When `ansible-playbook --list-hosts` exits non-zero, the plan command SHALL exit 1 naming the host-order read and SHALL save no plan.

#### Scenario: The k3s agent role
- **WHEN** the recorded run of the k3s agent role changes the agent config template with `diff: false` and the `systemd` task with the rendered state `restarted`, and reads the join token with `no_log`
- **THEN** the host has exactly two changes, the template with the diff hidden and the `systemd` task, and the disruptive class `service-restart:k3s-agent`

#### Scenario: A reboot
- **WHEN** the recorded run of node-2 runs `ansible.builtin.reboot`
- **THEN** node-2 has the disruptive class `reboot`

#### Scenario: Play order in plan
- **WHEN** `ansible-playbook --list-hosts` lists `zeta.example.com` before `alpha.example.com`
- **THEN** `plan.hosts` lists `zeta.example.com` before `alpha.example.com`

#### Scenario: Host-order failure
- **WHEN** `ansible-playbook --list-hosts` exits non-zero
- **THEN** the plan command exits 1 naming `ansible-playbook --list-hosts` and saves no plan

### Requirement: Output formats and the dry run
The command SHALL print a title, the commit that it read, a table of hosts sorted by host name, a table of tasks sorted by host name, a footer line naming the apply order of disruptive hosts when any host is disruptive, and the plan id with `--format table`, the default, and the plan model with `--format json` or `yaml`. With `--dry-run` it SHALL start no process, also for an agent on a repo at `none`, and SHALL list the git commands of the read, the inventory listing, the collection install, the `ansible-runner` run and the write of the record.

#### Scenario: A dry run of a branch
- **WHEN** an agent runs the command with `--ref fix/k3s --dry-run` on a repo at `none`
- **THEN** the command exits 0, starts no process, and lists the requests in order

#### Scenario: Report table name order and apply order
- **WHEN** `plan.hosts` holds disruptive hosts `zeta.example.com` then `alpha.example.com`
- **THEN** the host table rows show `alpha.example.com` before `zeta.example.com`, and the footer names `zeta.example.com` before `alpha.example.com` as the apply order
