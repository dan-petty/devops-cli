# Tasks

## 1. Let brainmcp read the job digest hashes

Kind: behavior.

Reads: `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/k8s/cluster_secrets.py`, `tests/support/valkey_acl_scenarios.py`, `tests/support/valkey_recording.py`.

Changes: `src/devops_cli/k8s/cluster_secrets.py`, `tests/k8s/test_cluster_secrets.py`, `tests/support/valkey_acl_scenarios.py`, `tests/valkey/test_roadmap_state_acl_contract.py`, `tests/fixtures/valkey/recorded_acl_exchanges.json`.

- [x] 1.1 Add `test_brainmcp_may_measure_each_hash_that_the_brain_state_cycle_measures` to `tests/k8s/test_cluster_secrets.py`, and the ACL scenario `brainmcp_measures_each_brain_hash`. Run both on the base: the unit test names `roadmap:v1:brain-jobdigest:example/app`, and the scenario on a server with the old aclfile raises `BrainStoreError: The brain store failed MEMORY: ValkeyCommandError`.
  - Verification: `$ uv run pytest tests/k8s/test_cluster_secrets.py -k brainmcp_may_measure`
- [x] 1.2 Add `%R~roadmap:v1:brain-jobdigest*` to the `brainmcp` line of `ROADMAP_STATE_VALKEY_ACL_TEMPLATE`, and record the ACL exchanges again on a new `valkey/valkey:9.2.2` server.
  - Verification: `$ uv run pytest tests/k8s/test_cluster_secrets.py tests/valkey/test_roadmap_state_acl_contract.py tests/roadmap/test_brain_state_metrics.py tests/roadmap/test_brain_store.py`

## 2. Documents

Kind: documents.

Reads: `docs/CLUSTER.md`.

Changes: `docs/CLUSTER.md`.

- [x] 2.1 Name `brain-jobdigest*` in the read column of the `brainmcp` row of `docs/CLUSTER.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, run `uv run devops k8s push-secrets --only devops/valkey-roadmap-auth --plan`, then the command with no `--plan`. Then confirm that `count by (job) (target_info{job="brain-mcp"})` and `devops_cli_brain_hash_total_bytes` have series within 2 minutes, and post the result on #10904.
