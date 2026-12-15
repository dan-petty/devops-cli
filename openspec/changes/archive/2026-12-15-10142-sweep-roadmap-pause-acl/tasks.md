# Tasks

- [x] Update `tests/k8s/test_cluster_secret_plan.py`, `tests/support/valkey_acl_scenarios.py`, and `tests/valkey/test_roadmap_state_acl_contract.py` for `sweep` reading `roadmap:pause`.
- [x] Add `%R~roadmap:pause` to `user sweep` in `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` (`src/devops_cli/k8s/cluster_secrets.py`).
- [x] Re-record `tests/fixtures/valkey/recorded_acl_exchanges.json` against real `valkey-server` and verify all ACL and cluster-secret tests pass.
- [x] Verify `devops docs check` passes.
