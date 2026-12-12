# Tasks

## 1. Prove the ACL premise on a real valkey-server

Kind: behavior. Reads: `src/devops_cli/k8s/cluster_secrets.py`, `tests/support/valkey_recording.py`, `tests/support/valkey_replay.py`, `tests/conftest.py`. Changes: `tests/support/valkey_acl_scenarios.py`, `tests/support/valkey_recording.py`, `tests/support/valkey_replay.py`, `tests/valkey/test_roadmap_state_acl_contract.py`, `tests/fixtures/valkey/recorded_acl_exchanges.json`, `tests/security/test_scanner_record.py`, `tests/conftest.py`, `tests/invariants/test_hermetic_floor.py`.

- [x] 1.1 Add the ACL scenarios and `tests/valkey/test_roadmap_state_acl_contract.py`, which fails with no record.
  - Verification: `$ uv run pytest -n 4 tests/valkey/test_roadmap_state_acl_contract.py` fails on the base
- [x] 1.2 Add `test_a_record_test_reaches_a_loopback_port_that_no_socket_of_the_run_binds`, then let a test with the `record` mark reach a loopback port that another process binds.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_hermetic_floor.py`
- [x] 1.3 Record the scenarios from Valkey 9.2.1 with the test aclfile of the current template through `test_record_valkey_runs[acl]`, keep the SHA-256 of the template in the record, and run gitleaks on the record. `sweep` reads the sentinel under `%R~`, so the premise holds.
  - Verification: `$ uv run pytest -n 4 tests/valkey/test_roadmap_state_acl_contract.py tests/valkey/test_valkey_contract.py tests/security/test_scanner_recording_route.py`

## 2. Delete the exact keys of the request windows

Kind: behavior. Reads: `src/devops_cli/roadmap/shared_state.py`. Changes: `src/devops_cli/roadmap/shared_state.py`, `tests/roadmap/test_shared_state.py`.
Adds: `RequestWindows.clear`

- [x] 2.1 Add `test_clear_deletes_each_window_of_the_installation_and_no_other`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_shared_state.py` fails on the base
- [x] 2.2 Add `RequestWindows.clear`, which calls `MovingWindowRateLimiter.clear` for each window.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_shared_state.py`

## 3. Declare the passwords of sweep and metrics

Kind: behavior. Reads: `src/devops_cli/config/env.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/valkey/cache.py`. Changes: `src/devops_cli/config/env.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/valkey/cache.py`, `tests/security/test_config_declarations.py`, `tests/commands/test_config_audit_keys.py`.
Adds: `roadmap.state.sweep_password`, `roadmap.state.metrics_password`, `roadmap_state_client_as`

- [x] 3.1 Declare the two credentials and their variables in `tests/security/test_config_declarations.py` and `tests/commands/test_config_audit_keys.py`.
  - Verification: `$ uv run pytest -n 4 tests/security/test_config_declarations.py tests/commands/test_config_audit_keys.py` fails on the base
- [x] 3.2 Add the credentials, their resolvers and `roadmap_state_client_as`.
  - Verification: `$ uv run pytest -n 4 tests/security/test_config_declarations.py tests/commands/test_config_audit_keys.py tests/valkey/test_roadmap_state_tier.py`

## 4. Run the rows of the store in the cluster

Kind: behavior. Reads: `src/devops_cli/commands/k8s/valkey_roadmap_check.py`, `src/devops_cli/commands/k8s/browser_check.py`, `src/devops_cli/commands/k8s/cluster_jobs.py`. Changes: `src/devops_cli/commands/k8s/valkey_roadmap_check.py`, `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `tests/commands/k8s/test_valkey_roadmap_check.py`, `tests/support/valkey_acl_scenarios.py`, `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md`, `docs/ENV_VARS.md`.
Adds: `--in-cluster`, `--only`, `VALKEY_ROADMAP_CHECK_TEMPLATE`

- [x] 4.1 Write the tests of `--in-cluster`, `--only`, the order with the sentinel first, the exit codes 0, 75 and 1, the 3 clients, the probe keys, the workstation Job and the dry run, and the ACL scenario `check_writes_the_sentinel_as_router`.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_valkey_roadmap_check.py tests/valkey/test_roadmap_state_acl_contract.py` fails on the base
- [x] 4.2 Build the rows, `_row`, the exit rule, the clients, the clock of the sentinel row and the workstation Job. Remove `KEYS` and the shared router-as-sweep client. Run `devops docs generate`.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_valkey_roadmap_check.py tests/valkey/test_roadmap_state_acl_contract.py tests/lang/test_language_catalogs.py`

## 5. Gate the readiness of a new Service pod

Kind: behavior. Reads: `src/devops_cli/server/service.py`, `src/devops_cli/k8s/lease.py`. Changes: `src/devops_cli/server/service.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/messages.py`, `tests/server/test_service_start_gate.py`.
Adds: `CONST_SERVICE_START_GATE_RETRY_SECONDS`, `start_gate_seconds`

- [x] 5.1 Write `tests/server/test_service_start_gate.py`: a standby pod with no Lease on a store with no sentinel stays unready, the sentinel write opens the gate, the Lease opens the gate, a store that does not answer holds the gate, a later loss of the store keeps the pod ready, a gate that ends with an error reports unhealthy, and a pod with no store reports ready at once.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_start_gate.py` fails on the base
- [x] 5.2 Add the task `service-start-gate`, its cancel in `drain_and_stop`, its health rule and its messages.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_start_gate.py tests/server/test_service_rows_lease.py tests/server/test_service_shared_state.py`

## 6. Add the check template and the alert text

Kind: other. Reads: `k8s/devops/cronjob-stage.yaml`. Changes: `k8s/devops/cronjob-valkey-roadmap-check.yaml`, `k8s/devops/kustomization.yaml`, `.trivyignore.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/valkey_roadmap_tests.yaml`, `k8s/README.md`.

- [x] 6.1 Add the suspended CronJob in wave 0 and its KSV-0125 exception. Give `ValkeyRoadmapSentinelMissing` the cases of a missing sentinel, the read of the AOF and the probe pod, Job and keys of the check.
  - Verification: `$ uv run devops k8s lint k8s/devops && uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## 7. Documents

Kind: other. Changes: `docs/adr/0068-releases-of-the-roadmap-service-wait-for-the-store-sentinel.md`, `docs/adr/0047-valkey-keys-are-coordination-keys-or-cache-keys.md`, `docs/adr/README.md`, `docs/CLUSTER.md`, `docs/SERVICE_PATTERNS.md`, `src/devops_cli/config/constants.py`, `openspec/specs/`.

- [x] 7.1 Write ADR 0068, amend ADR 0047, write the start gate and the steps of a missing sentinel in `docs/CLUSTER.md`, the RL4 exception in `docs/SERVICE_PATTERNS.md`, and the spec deltas without a password in argv (#9483).
  - Verification: `$ uv run devops docs check && uv run devops openspec validate --archived`

## Workflow follow-up

- Pending an agent: after the release, read `kubectl -n devops get rs -l app.kubernetes.io/name=roadmap-service` (the new ReplicaSet has 1 ready pod) and the log line `The start gate of the Service opened` of the new pod. A server dry run of a Job from `cronjob/valkey-roadmap-check` as `system:serviceaccount:devops:roadmap-service` is refused by the admission policy. `uv run devops k8s valkey-roadmap-check` passes each row. Do not run `--init-sentinel`, and do not delete the live sentinel. Post the result as one comment on #9468.
- Follow-up items, each only when the owner wants it: #9507 (hold the Job templates of the roadmap Service during a held release), #9508 (apply the admission policies and the Role of the Service with a held release, after the item before it), #9509 (an alert for a held rollout, only when the live alerts prove too slow or too vague).
- #9510: a run of `uv run pytest -m record` fails the workspace tripwire, because each recorder writes a tracked fixture.
- #9469: the rows that open an incident issue stop with the rounds.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
