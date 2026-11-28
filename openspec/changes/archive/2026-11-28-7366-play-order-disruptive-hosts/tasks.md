# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for `--list-hosts` parsing/invocation, play order in `plan.hosts`, sorted report tables, apply-order footer line, and non-zero `--list-hosts` failure
  - Verification: `$ uv run pytest tests/infra/test_ansible_facts.py tests/infra/test_plan.py tests/commands/test_infra_plan.py tests/commands/test_infra_apply.py`
- [x] 1.2 Implement `list_hosts_argv`, `parse_list_hosts`, `read_play_hosts`, ordered `host_plans`, sorted `plan_tables`, and `render_plan_footer` apply order
  - Verification: `$ uv run devops ci test tests/infra tests/commands/test_infra_plan.py tests/commands/test_infra_drift.py tests/commands/test_infra_apply.py`

## 2. Documents

- [x] 2.1 Update OpenSpec `infra-plan` delta specification
  - Verification: `$ uv run devops openspec check`
