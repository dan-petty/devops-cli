## MODIFIED Requirements

### Requirement: The infra host-key scan writes known_hosts before Ansible
`devops infra plan` and `devops infra apply` SHALL scan each in-service inventory host with `ssh-keyscan` bounded by `DEFAULT_INFRA_ANSIBLE_READ_TIMEOUT_SECONDS`, keep lines of other hosts, replace stale lines of scanned hosts once, and write `known_hosts` with mode `0600` before Ansible runs. When a host of the run gives no key, the scan SHALL raise `InfraReadError` naming the host and write no `known_hosts` file.

#### Scenario: Scan writes host keys and fails on absent key
- **WHEN** `tests/infra/test_host_keys.py` runs `write_known_hosts` with a fake `ssh-keyscan` and runs `devops infra plan` and `devops infra apply`
- **THEN** `known_hosts` holds the scanned keys with mode `0600` before each Ansible run, preserves non-inventory hosts, and raises `InfraReadError` without writing a file when a host of the run returns no key

## ADDED Requirements

### Requirement: A host outside the run cannot stop the host-key scan
The hosts of a run are the hosts of its plays under the limit, and for an apply the hosts of the saved plan. Another in-service host that gives no key SHALL NOT stop `devops infra plan` or `devops infra apply`. The scan SHALL keep the lines of that host in `known_hosts` and log a warning that names it.

#### Scenario: A host outside the limit gives no key
- **WHEN** `ssh-keyscan` of `node-1` fails, and a test runs `devops infra plan` and `devops infra apply` with the limit `node-3`
- **THEN** both exit 0, and a plan with no limit exits 1 and names `node-1`

#### Scenario: A host of the limit gives no key
- **WHEN** a test saves a plan with the limit `node-3`, `ssh-keyscan` of `node-3` then fails, and the test runs the apply of that plan and a new plan with the same limit
- **THEN** both exit 1 and name `node-3`
