# Design

## Decisions

- Add `list_hosts_argv`, `parse_list_hosts`, and `read_play_hosts` to `src/devops_cli/infra/ansible_facts.py`, raising `InfraReadError` with `ERRORS.infra.read_failed` (`command="ansible-playbook --list-hosts"`) when `--list-hosts` exits non-zero.
- Pass the resolved `pattern` (`host_pattern(request.limit, ansible.offline_group)`) and `request.tags` to `read_play_hosts` before `Playbook.run`, so a failed `--list-hosts` check stops before running `ansible-runner` and leaves no saved plan.
- Pass `host_order` into `host_plans(...)` so `plan.hosts` keeps play order without changing direct `host_plans(..., host_order=None)` callers.
- In `plan_tables(plan)`, sort `plan.hosts` by `host.host` so host and task tables stay name-sorted.
- In `render_plan_footer(plan)`, emit `MESSAGES.infra.plan_apply_order` (`"Apply order for disruptive hosts: {hosts}"`) before `plan_saved` when any host has a disruptive class.

## Rejected alternatives

- Keep `plan.hosts` sorted by name and store apply order in a second field: splits host order across two fields and requires `plan_id` schema drift.
- Parse playbook YAML for `hosts:` patterns: misses dynamic inventory and Ansible group ordering rules.
- Ignore non-zero `--list-hosts` exit codes: risks running disruptive hosts in unsafe alphabetical order.
