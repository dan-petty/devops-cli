# Proposal: #7366

## Why

`devops infra plan` sorts `plan.hosts` by host name, and `devops infra apply` runs disruptive hosts in `plan.hosts` order. When a server host sorts after agent hosts alphabetically, an upgrade play (`hosts: k3s_server:k3s_agent`) applies agents before the control-plane server.

## What Changes

- Read the play host order in `src/devops_cli/infra/ansible_facts.py` with `ansible-playbook --list-hosts` passing the playbook, inventory sources, `--limit`, and `--tags`.
- Fail `run_plan` without saving a plan if `ansible-playbook --list-hosts` exits non-zero.
- Order `host_plans` in `src/devops_cli/infra/plan.py` by play host order while sorting `plan_tables` rows by host name and printing the disruptive apply order in `render_plan_footer`.
- Keep `apply.py` running disruptive hosts in `plan.hosts` order.
- Update infra test fixtures and add regression tests in `tests/infra/test_ansible_facts.py`, `tests/infra/test_plan.py`, `tests/commands/test_infra_plan.py`, and `tests/commands/test_infra_apply.py`.

## Capabilities

- `infra-plan`: Order `plan.hosts` from `ansible-playbook --list-hosts`, sort report tables by host name, display disruptive apply order in the footer, and fail with no saved plan if `--list-hosts` fails.

## Impact

- Modified files: `src/devops_cli/infra/ansible_facts.py`, `src/devops_cli/infra/plan.py`, `src/devops_cli/lang/en/messages.py`, `tests/infra/test_ansible_facts.py`, `tests/infra/test_plan.py`, `tests/commands/test_infra_plan.py`, `tests/commands/test_infra_drift.py`, `tests/infra/test_infra_drift_all.py`, `tests/commands/test_infra_apply.py`.

## Feasibility

Confirmed in `src/devops_cli/infra/plan.py:279` (`for host in sorted(hosts)`), `src/devops_cli/infra/apply.py:540` (`[host for host in plan.hosts if host.disruptive]`), and verified `ansible-playbook --list-hosts` output with Ansible 2.22.0 in the workspace.

## Existing Tool Considered

Uses `ansible/ansible` (`ansible-playbook --list-hosts`), already installed in the tool environment (`in-use` verdict in #7366 alternatives check of `2026-11-27`).
