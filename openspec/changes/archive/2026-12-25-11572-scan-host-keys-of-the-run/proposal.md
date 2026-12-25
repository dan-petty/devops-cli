# Proposal: #11572

## Why

`devops infra plan` and `devops infra apply` stop when one in-service host of the inventory gives no SSH host key, also with a limit that leaves this host out (#11572). A devcontainer on a cluster node can have the address of its node and no SSH server. Its own node then never answers, so no plan and no apply runs for any host from that workstation.

## What Changes

- A host of the run must give a key, as before. The hosts of a run are the hosts of its plays under the limit, or the hosts of the saved plan.
- Each other in-service host is still scanned, because a task can delegate to it. When it gives no key, its lines in `known_hosts` stay, a warning names it, and the run goes on.
- A host that does not answer in time gives the same error as one with no key. Before, the timeout came out as a Python error.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-implement-runner`: which hosts stop the host-key scan.

## Impact

- Source: `src/devops_cli/infra/host_keys.py`, `plan.py`, `apply.py`.
- Tests: `tests/infra/test_host_keys.py`.
- Documents: `docs/CLUSTER.md`, the SSH key of the infra pods.
- No setting, command, option, metric or manifest changes.

## Security

The host key check of Ansible stays on. A task that delegates to a host with no key in `known_hosts` fails, and it does not accept an unknown key.

## Feasibility

**Premise verdict:** holds

On 2026-12-25, `devops infra plan` with a limit on one host stopped with `ssh-keyscan for host` of another host, before Ansible started. `write_known_hosts` got no limit from its two callers.

## Existing Tool Considered

`ssh-keyscan` and the host key check of Ansible do the work, and both are in use. `ansible-playbook --list-hosts` already gives the hosts of the run. The change is about 20 lines. Internal code deleted: none.
