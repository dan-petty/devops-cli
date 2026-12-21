# Proposal: brainmcp reads the job digest hashes

## Why

The `brain-mcp` Deployment sends no metrics (#10904), so no brain alert can fire and the SLO rules of `brain-mcp` have no data. The state loop of the brain endpoint runs every 60 s, but each cycle fails before it sets a gauge. `measure_hashes` sends one `MEMORY USAGE` pipeline for each brain hash of each scope, and the job digest key `roadmap:v1:brain-jobdigest:<owner>/<name>` is one of them. The ACL user `brainmcp` holds no selector on that key, so Valkey refuses the command with `NOPERM`, the pipeline fails, and the cycle sends no sample. The process then records no metric, so it exports none and Prometheus has no `target_info{job="brain-mcp"}`.

## What Changes

- Add the read selector `%R~roadmap:v1:brain-jobdigest*` to the `brainmcp` line of `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` in `src/devops_cli/k8s/cluster_secrets.py`.
- Add a unit test that fails when a key of `measure_hashes` is outside the `brainmcp` selectors, and an ACL scenario that `brainmcp` measures each brain hash of a scope on a real `valkey-server`. Record the ACL exchanges again.
- Name `brain-jobdigest*` in the `brainmcp` row of `docs/CLUSTER.md`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-state/store`: `brainmcp` reads the job digest hashes, and a scenario proves that it measures each brain hash of a scope.

## Impact

- Code: `src/devops_cli/k8s/cluster_secrets.py` (the aclfile template).
- Tests: `tests/k8s/test_cluster_secrets.py`, `tests/support/valkey_acl_scenarios.py`, `tests/valkey/test_roadmap_state_acl_contract.py`, `tests/fixtures/valkey/recorded_acl_exchanges.json`.
- Document: `docs/CLUSTER.md`.
- Live cluster: the aclfile is the derived key `users.acl` of Secret `devops/valkey-roadmap-auth`. It changes only when an agent runs `uv run devops k8s push-secrets --only devops/valkey-roadmap-auth` after the release. The push restarts `deployment/valkey-roadmap`, and the passwords do not change.
- The same fix lets a workstation proposal through `brain-mcp` pass its caps: `_caps_refusal` calls the same `_measure` pipeline and failed with the same `NOPERM`.

Fits one pull request.

## Feasibility

**Premise verdict:** holds, with another cause than the issue supposed.

- Loki holds a `WARN` log record of `service_name="brain-mcp"` from `devops_cli.roadmap.brain_state_metrics` every 60 s: `The brain state cycle could not read the store: The brain store failed MEMORY: ValkeyCommandError`. The record goes out over OTLP only: the logger of the module has no stdout handler, so the pod log shows no error.
- A local run of `devops mcp serve --transport streamable-http --role brain` with a stub store sends `/v1/metrics` with `devops_cli_brain_hash_total_bytes` to a local OTLP sink. The tracer, the meter and the periodic export work in this process.
- A `valkey/valkey:9.2.2` container that loads the aclfile of the template refuses `MEMORY USAGE roadmap:v1:brain-jobdigest:example/app SAMPLES 0` as `brainmcp` with `NoPermissionError`, and gives the size of the entry, deny and pending keys.
- `devops-mcp-server` records no metric in its own process and no rule reads one, so its missing `target_info` has another reason and is not part of this change.

## Existing Tool Considered

The fix is one selector of the Valkey ACL, which the store already uses. It builds no component and adds no dependency. The tests use the existing recording of `tests/support/valkey_recording.py`.
