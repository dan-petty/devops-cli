# Tasks

Part 1 is the first pull request of #4563 and ticks groups 1 to 9. Part 2, the next pull request of #4563, ticks groups 10 to 15 and archives the change.

## 1. Pin limits with Valkey storage

Kind: other. Reads: `pyproject.toml`, `uv.lock`. Changes: `pyproject.toml`, `uv.lock`.

- [x] 1.1 Add `limits[valkey]==5.8.0` to `pyproject.toml` and update `uv.lock` with `uv lock`.
  - Verification: `$ uv run devops ci lockfile`

## 2. Expose the vetted client pool, fail-closed error, and shared-state constants

Kind: behavior. Reads: `src/devops_cli/valkey/client.py`, `src/devops_cli/exceptions/roadmap.py`, `src/devops_cli/exceptions/__init__.py`, `src/devops_cli/config/constants.py`, `tests/roadmap/test_roadmap_limit_classes.py`, `tests/valkey/test_valkey_cache_tier.py`, `tests/roadmap/test_roadmap_failure.py`, `tests/docs/test_exceptions.py`. Changes: `src/devops_cli/valkey/client.py`, `src/devops_cli/exceptions/roadmap.py`, `src/devops_cli/exceptions/__init__.py`, `src/devops_cli/config/constants.py`, `tests/roadmap/test_roadmap_limit_classes.py`.
Adds: `connection_pool`, `call`, `SharedStateUnavailableError`, `CONST_EXIT_TEMPFAIL`, `CONST_ROADMAP_DELIVERY_MARK_SECONDS`, `CONST_ROADMAP_WINDOW_WAIT_SLICE_SECONDS`, `CONST_ROADMAP_WINDOW_WAIT_FLOOR_SECONDS`

- [x] 2.1 Classify the three shared-state constants in `tests/roadmap/test_roadmap_limit_classes.py` so the limit-class test fails before the constants are added to `src/devops_cli/config/constants.py`.
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_limit_classes.py` fails on the base
- [x] 2.2 Add `CONST_EXIT_TEMPFAIL` (75), `CONST_ROADMAP_DELIVERY_MARK_SECONDS`, `CONST_ROADMAP_WINDOW_WAIT_SLICE_SECONDS` and `CONST_ROADMAP_WINDOW_WAIT_FLOOR_SECONDS` to `src/devops_cli/config/constants.py`, add `SharedStateUnavailableError` (`SHARED_STATE_UNAVAILABLE`, exit 75) to `src/devops_cli/exceptions/roadmap.py` and `src/devops_cli/exceptions/__init__.py`, and expose `connection_pool` and `call` on `ValkeyClient` in `src/devops_cli/valkey/client.py`.
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_limit_classes.py tests/valkey/test_valkey_cache_tier.py tests/docs/test_exceptions.py` passes

## 3. Add the shared-state failure messages to ServeMessages

Kind: behavior. Reads: `src/devops_cli/lang/en/messages.py`, `tests/lang/test_language_catalogs.py`, `tests/roadmap/refine/test_roadmap_refine_tracker.py`. Changes: `src/devops_cli/lang/en/messages.py`.
Adds: `shared_windows_closed`, `shared_state_unavailable`, `shared_state_unconfigured`, `shared_state_sentinel_missing`

- [x] 3.1 Verify `tests/lang/test_language_catalogs.py` against `ServeMessages` before adding the shared-state failure messages.
  - Verification: `$ uv run devops ci test tests/lang/test_language_catalogs.py` fails on the base
- [x] 3.2 Add `shared_windows_closed`, `shared_state_unavailable`, `shared_state_unconfigured` and `shared_state_sentinel_missing` to `ServeMessages` in `src/devops_cli/lang/en/messages.py`.
  - Verification: `$ uv run devops ci test tests/lang/test_language_catalogs.py` passes
- [x] 3.3 Regenerate the reference documents with `uv run devops docs generate`.
  - Verification: `$ uv run devops ci docs`

## 4. Add the shared keys of an installation in shared_state.py

Kind: behavior. Reads: `src/devops_cli/valkey/client.py`, `src/devops_cli/valkey/cache.py`, `src/devops_cli/github/repo_ref.py`. Changes: `src/devops_cli/roadmap/shared_state.py` (new), `tests/roadmap/test_shared_state.py` (new).
Adds: `SENTINEL_KEY`, `WINDOW_KEY_PREFIX`, `RequestLimits`, `SharedState`, `RequestWindows`, `DeliveryMarks`, `shared_state_client`
New lines: `src/devops_cli/roadmap/shared_state.py` 359, `tests/roadmap/test_shared_state.py` 233

- [x] 4.1 Write the failing tests of the request windows, the GraphQL hold, the halt, the sentinel, the clock skew, the delivery marks and the closed failure in `tests/roadmap/test_shared_state.py`.
  - Verification: `$ uv run devops ci test tests/roadmap/test_shared_state.py -n 4` fails on the base
- [x] 4.2 Implement `RequestLimits`, `SharedState`, `RequestWindows`, `DeliveryMarks` and `shared_state_client` in `src/devops_cli/roadmap/shared_state.py`.
  - Verification: `$ uv run devops ci test tests/roadmap/test_shared_state.py -n 4` passes

## 5. Add the ACL users router and sweep and their generated credentials

Kind: behavior. Reads: `src/devops_cli/k8s/cluster_secrets.py`, `tests/k8s/test_cluster_secret_plan.py`, `tests/k8s/test_cluster_secret_push.py`, `tests/commands/k8s/test_k8s.py`, `tests/invariants/test_k8s_manifests.py`, `tests/k8s/test_cluster_secrets.py`. Changes: `src/devops_cli/k8s/cluster_secrets.py`, `tests/k8s/test_cluster_secret_plan.py`, `tests/k8s/test_cluster_secret_push.py`, `tests/commands/k8s/test_k8s.py`, `tests/invariants/test_k8s_manifests.py`.
Adds: `ROADMAP_STATE_VALKEY_ROUTER_KEY`, `ROADMAP_STATE_VALKEY_SWEEP_KEY`

- [x] 5.1 Change the tests of Secret row `devops/valkey-roadmap-auth` and its derived `users.acl` key in `tests/k8s/test_cluster_secret_plan.py`, `tests/k8s/test_cluster_secret_push.py`, `tests/commands/k8s/test_k8s.py` and `tests/invariants/test_k8s_manifests.py` for the users `router` and `sweep`, so that they fail.
  - Verification: `$ uv run devops ci test tests/k8s/test_cluster_secret_plan.py tests/k8s/test_cluster_secret_push.py tests/commands/k8s/test_k8s.py tests/invariants/test_k8s_manifests.py -n 4` fails on the base
- [x] 5.2 Add `router` and `sweep` to `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` and their generated entries of `token_urlsafe(32)` to `CLUSTER_SECRETS` in `src/devops_cli/k8s/cluster_secrets.py`.
  - Verification: `$ uv run devops ci test tests/k8s/test_cluster_secret_plan.py tests/k8s/test_cluster_secret_push.py tests/commands/k8s/test_k8s.py tests/invariants/test_k8s_manifests.py -n 4` passes

## 6. Add the command devops roadmap halt

Kind: behavior. Reads: `src/devops_cli/commands/roadmap.py`, `src/devops_cli/roadmap/shared_state.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `tests/commands/test_roadmap_split.py`, `tests/lang/test_language_catalogs.py`, `tests/commands/test_gh_cmd.py`, `tests/roadmap/refine/test_roadmap_refine_tracker.py`. Changes: `src/devops_cli/commands/roadmap.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/commands/roadmap_halt.py` (new), `tests/commands/test_roadmap_halt.py` (new).
Adds: `halt_cmd`
New lines: `src/devops_cli/commands/roadmap_halt.py` 69, `tests/commands/test_roadmap_halt.py` 93

- [x] 6.1 Write the failing CLI tests of `devops roadmap halt` in `tests/commands/test_roadmap_halt.py`.
  - Verification: `$ uv run devops ci test tests/commands/test_roadmap_halt.py -n 4` fails on the base
- [x] 6.2 Add `src/devops_cli/commands/roadmap_halt.py`, register `halt` in `src/devops_cli/commands/roadmap.py`, and add its help and messages in `src/devops_cli/lang/en/help.py` and `src/devops_cli/lang/en/messages.py`.
  - Verification: `$ uv run devops ci test tests/commands/test_roadmap_halt.py tests/commands/test_roadmap_split.py -n 4` passes
- [x] 6.3 Regenerate the documentation with `uv run devops docs generate`.
  - Verification: `$ uv run devops ci docs`

## 7. Regenerate reference documentation for halt and SharedStateUnavailableError

Kind: other. Reads: `src/devops_cli/commands/roadmap.py`, `src/devops_cli/commands/roadmap_halt.py`, `src/devops_cli/exceptions/roadmap.py`. Changes: `docs/CLI_REFERENCE.md`, `docs/commands/roadmap.md`, `docs/ERRORS.md`.

- [x] 7.1 Run `uv run devops docs generate` to update `docs/CLI_REFERENCE.md`, `docs/commands/roadmap.md` and `docs/ERRORS.md`.
  - Verification: `$ uv run devops ci docs`

## 8. Update the stage jobs setting description

Kind: other. Reads: `src/devops_cli/config/settings.py`, `docs/ENV_VARS.md`. Changes: `src/devops_cli/config/settings.py`, `docs/ENV_VARS.md`.

- [x] 8.1 Remove the pending `#4563` cue from `RoadmapStageConfig.jobs` in `src/devops_cli/config/settings.py` and regenerate `docs/ENV_VARS.md`.
  - Verification: `$ uv run devops ci --check --only docs`

## 9. Document the users, coordination keys, and service pattern checks

Kind: other. Reads: `docs/CLUSTER.md`, `k8s/README.md`, `docs/SERVICE_PATTERNS.md`. Changes: `docs/CLUSTER.md`, `k8s/README.md`, `docs/SERVICE_PATTERNS.md`.

- [x] 9.1 Describe `router`, `sweep` and the coordination keys in `docs/CLUSTER.md`, add the two new entries to the Cluster Secrets table in `k8s/README.md`, and update the checks of ST2, CL4 and BG1 in `docs/SERVICE_PATTERNS.md`.
  - Verification: `$ uv run devops ci --check --only docs`

## 10. Wire the Service and router to the shared keys (part 2)

Kind: behavior. Reads: `src/devops_cli/roadmap/shared_state.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/server/service.py`, `src/devops_cli/server/routes/webhooks.py`, `tests/server/test_server_service.py`, `tests/server/routes/test_webhooks_brain.py`. Changes: `src/devops_cli/config/settings.py`, `src/devops_cli/server/service.py`, `src/devops_cli/server/routes/webhooks.py`, `tests/server/test_service_shared_state.py` (new).
New lines: `tests/server/test_service_shared_state.py` 180

- [ ] 10.1 Write the failing tests in `tests/server/test_service_shared_state.py`: the Service admits each request through `RequestWindows`, reads `round_hold` at the start of each round, writes the GraphQL hold and the halt through `SharedState`, and marks deliveries through `DeliveryMarks`; a round with the store down exits 75 after a wait of at most 60 seconds, while the router answers 202 and the implement deadline row runs.
  - Verification: `$ uv run devops ci test tests/server/test_service_shared_state.py -n 4` fails on the base
- [ ] 10.2 Add the settings of the content windows to `src/devops_cli/config/settings.py`, wire `src/devops_cli/server/service.py` and `src/devops_cli/server/routes/webhooks.py` to the shared keys, and add the gauges of the halt and the clock skew.
  - Verification: `$ uv run devops ci test tests/server/test_service_shared_state.py tests/server/test_server_service.py -n 4` passes

## 11. Wire the stage Job and runner Job to the shared windows (part 2)

Kind: behavior. Reads: `src/devops_cli/roadmap/shared_state.py`, `src/devops_cli/roadmap/stage/stage_job.py`, `tests/roadmap/stage/test_roadmap_stage_github_snapshot.py`. Changes: `src/devops_cli/roadmap/stage/stage_job.py`, `tests/roadmap/stage/test_stage_shared_windows.py` (new).
New lines: `tests/roadmap/stage/test_stage_shared_windows.py` 100

- [ ] 11.1 Write the failing tests in `tests/roadmap/stage/test_stage_shared_windows.py` asserting that a stage Job and a runner Job admit GitHub requests through `RequestWindows` in `valkey-roadmap`.
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_stage_shared_windows.py -n 4` fails on the base
- [ ] 11.2 Wire `src/devops_cli/roadmap/stage/stage_job.py` and the runner Job to admit GitHub requests through `RequestWindows`.
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_stage_shared_windows.py tests/roadmap/stage/test_roadmap_stage_github_snapshot.py -n 4` passes

## 12. Remove file-based budget, halt, pause, and delivery caches (part 2)

Kind: other. Reads: `src/devops_cli/server/service.py`, `src/devops_cli/server/routes/webhooks.py`, `src/devops_cli/roadmap/stage/stage_job.py`, `src/devops_cli/config/constants.py`. Changes: `src/devops_cli/server/service.py`, `src/devops_cli/server/routes/webhooks.py`, `src/devops_cli/roadmap/stage/stage_job.py`, `src/devops_cli/config/constants.py`.

- [ ] 12.1 In `src/devops_cli/server/service.py`, `src/devops_cli/server/routes/webhooks.py`, `src/devops_cli/roadmap/stage/stage_job.py` and `src/devops_cli/config/constants.py`, remove `RequestBudget`, its refund, `RoundPause._until`, `service-halt.json`, the budget and halt kinds of `StateRecord`, `DeliveryLRUCache`, `install_request_budget` and the ledger file of the runner Job, with their tests.
  - Verification: `$ ! git grep -n -e RequestBudget -e DeliveryLRUCache -e CONST_SERVICE_HALT_FILENAME -e install_request_budget -- src/ tests/`

## 13. Switch pod manifests to router and sweep (part 2)

Kind: other. Reads: `k8s/devops/roadmap-service/deployment.yaml`, `k8s/devops/cronjob-stage.yaml`, `k8s/devops/cronjob-runner.yaml`, `k8s/devops/configmap.yaml`, `k8s/devops/roadmap-service/networkpolicy-egress.yaml`. Changes: `k8s/devops/roadmap-service/deployment.yaml`, `k8s/devops/cronjob-stage.yaml`, `k8s/devops/cronjob-runner.yaml`, `k8s/devops/configmap.yaml`.

- [ ] 13.1 Update `k8s/devops/roadmap-service/deployment.yaml`, `k8s/devops/cronjob-stage.yaml`, `k8s/devops/cronjob-runner.yaml` and `k8s/devops/configmap.yaml` so the Service pod sends `router` and each Job that sends GitHub requests sends `sweep`, with the label `valkey-client: "true"` and an egress rule to the store.
  - Verification: `$ uv run devops ci --check --only kube-linter`

## 14. Add valkey-roadmap-check and alert rules (part 2)

Kind: behavior. Reads: `src/devops_cli/commands/k8s/`, `tests/prometheus/test_k8s_monitoring_alerting.py`, `tests/fixtures/prometheus_rules/`. Changes: `src/devops_cli/commands/k8s/valkey_roadmap_check.py` (new), `tests/commands/k8s/test_valkey_roadmap_check.py` (new), `tests/prometheus/test_k8s_monitoring_alerting.py`.
Adds: `valkey_roadmap_check_cmd`
New lines: `src/devops_cli/commands/k8s/valkey_roadmap_check.py` 120, `tests/commands/k8s/test_valkey_roadmap_check.py` 100

- [ ] 14.1 Write the failing tests in `tests/commands/k8s/test_valkey_roadmap_check.py` and the alert rule tests in `tests/prometheus/test_k8s_monitoring_alerting.py` for `redis_up == 0` for 5 minutes and a missing sentinel.
  - Verification: `$ uv run devops ci test tests/commands/k8s/test_valkey_roadmap_check.py tests/prometheus/test_k8s_monitoring_alerting.py -n 4` fails on the base
- [ ] 14.2 Add the `valkey-roadmap-check` subcommand of `k8s` (perimeter, ACL users, `appendonly`, clock skew, shared window and the write of the sentinel on a new store) and the two alert rules with their `promtool test rules` fixture.
  - Verification: `$ uv run devops ci test tests/commands/k8s/test_valkey_roadmap_check.py tests/prometheus/test_k8s_monitoring_alerting.py -n 4` passes

## 15. Document part 2 (part 2)

Kind: other. Reads: `docs/CLUSTER.md`, `k8s/README.md`, `README.md`, `docs/SERVICE_PATTERNS.md`. Changes: `docs/CLUSTER.md`, `k8s/README.md`, `README.md`, `docs/SERVICE_PATTERNS.md`.

- [ ] 15.1 Describe the move of the pods, the removed state files, the alerts and the live check in `docs/CLUSTER.md`, `k8s/README.md`, `README.md` and `docs/SERVICE_PATTERNS.md`.
  - Verification: `$ uv run devops ci --check --only docs`

## Criteria

- Group 4: Two clients on one fake server hit at most the limit in one window, together; the write limits hold across two clients.
- Group 4: A hold set by one client stops a round in the other until the reset.
- Group 6: A halt stays after a client restart; the gauge shows it; the clear command removes it only with `--confirm`.
- Group 10: A repeated delivery id gets the outcome of a repeated delivery from a second router process; a delivery whose target failed is not marked.
- Group 10: With Valkey down: no round starts, the router answers 202, the deadline row runs. With the sentinel missing: every caller fails closed.
- Group 14: Live (as `devops k8s` checks): the entries of a runner Job appear in the same window; a pod in another namespace cannot connect on 6379; each ACL user reaches only its keys.
- Group 15: The ConfigMap example and `README.md` list the new settings.
- Pending person: {"criterion": "Measure: budget file writes go to 0; secondary-limit answers (403 with `retry-after`) a week: 0.", "reason": "Requires running the Service and 2 Jobs on the cluster for 24 hours and measuring for one week after the release of part 2."}

## Workflow follow-up

- After the merge of part 1, an agent runs `uv run devops k8s push-secrets --only devops/valkey-roadmap-auth --plan`, then the push, and a second agent checks the scenarios of `roadmap-state/store` (SECURITY.md, Agent Steps).
- After the release of part 2, an agent runs the Service and 2 Jobs as the App for 24 hours and comments the shared window and 0 requests outside it on #4563. A week later it comments the count of secondary-limit answers (403 with `retry-after`).
- Record the `limits` moving-window `hit` exchange in `tests/valkey/test_valkey_contract.py` against a real `valkey-server` (#4557).
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
