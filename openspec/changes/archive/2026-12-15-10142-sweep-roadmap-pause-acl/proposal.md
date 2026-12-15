# Proposal: Grant sweep read access to roadmap:pause in valkey-roadmap ACL (#10142)

## Why

`WorkflowTemplate/roadmap-resolve` runs `devops roadmap resolve --skip-if-paused --phase prepare` as `valkey-roadmap` ACL user `sweep` (needed for GitHub budget coordination and record locks). However, `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` in `src/devops_cli/k8s/cluster_secrets.py` omitted `%R~roadmap:pause` from `user sweep`, causing every scheduled `roadmap-resolve` run to fail with `NOPERM` and exit 75, firing `RoadmapResolveNoSuccess`.

## What Changes

- Add `%R~roadmap:pause` to `user sweep` in `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` (`src/devops_cli/k8s/cluster_secrets.py`) so `sweep` can read `roadmap:pause` without write permission.
- Add `sweep_reads_the_pause` to `tests/support/valkey_acl_scenarios.py` and `tests/valkey/test_roadmap_state_acl_contract.py`, re-record `tests/fixtures/valkey/recorded_acl_exchanges.json` against real `valkey-server`, and update `tests/k8s/test_cluster_secret_plan.py`.

## Impact

- `src/devops_cli/k8s/cluster_secrets.py`
- `tests/support/valkey_acl_scenarios.py`
- `tests/valkey/test_roadmap_state_acl_contract.py`
- `tests/fixtures/valkey/recorded_acl_exchanges.json`
- `tests/k8s/test_cluster_secret_plan.py`
