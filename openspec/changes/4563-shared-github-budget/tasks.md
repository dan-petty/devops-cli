# Tasks

Part 1 is the first pull request of #4563 and ticks groups 1 to 4. Part 2, the next pull request of #4563, ticks groups 5 to 8 and archives the change.

## 1. Behavior: the shared keys of an installation

- [x] 1.1 Write the failing tests of the request windows, the GraphQL hold, the halt, the sentinel, the clock skew, the delivery marks and the closed failure in `tests/roadmap/test_shared_state.py`.
  - Verification: `$ uv run devops ci test tests/roadmap/test_shared_state.py -n 4`
- [x] 1.2 Add `limits[valkey]==5.8.0`, `ValkeyClient.connection_pool` and `ValkeyClient.call`, `SharedStateUnavailableError` (exit 75) and `src/devops_cli/roadmap/shared_state.py`.
  - Verification: `$ uv run devops ci test tests/roadmap/test_shared_state.py -n 4`

## 2. Behavior: the users router and sweep

- [x] 2.1 Change the tests of the Secret row `devops/valkey-roadmap-auth` for the users `router` and `sweep`, so that they fail.
  - Verification: `$ uv run devops ci test tests/k8s/test_cluster_secret_plan.py tests/k8s/test_cluster_secret_push.py tests/commands/k8s/test_k8s.py tests/invariants/test_k8s_manifests.py -n 4`
- [x] 2.2 Add the two users to `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` and their generated entries of `token_urlsafe(32)` to the row.
  - Verification: `$ uv run devops ci test tests/k8s/test_cluster_secret_plan.py tests/k8s/test_cluster_secret_push.py tests/commands/k8s/test_k8s.py tests/invariants/test_k8s_manifests.py -n 4`

## 3. Behavior: the command devops roadmap halt

- [x] 3.1 Write the failing CLI tests of `devops roadmap halt` in `tests/commands/test_roadmap_halt.py`.
  - Verification: `$ uv run devops ci test tests/commands/test_roadmap_halt.py -n 4`
- [x] 3.2 Add `src/devops_cli/commands/roadmap_halt.py`, its help and messages, and regenerate the documentation with `devops docs generate`.
  - Verification: `$ uv run devops ci test tests/commands/test_roadmap_halt.py tests/commands/test_roadmap_split.py -n 4`

## 4. Documents of part 1

- [x] 4.1 Describe the users and the coordination keys in `docs/CLUSTER.md`, the two new rows of the Cluster Secrets table in `k8s/README.md`, and the checks of ST2, CL4 and BG1 in `docs/SERVICE_PATTERNS.md`.
  - Verification: `$ uv run devops ci --check --only docs`

## 5. Behavior: the Service and the Jobs on the shared keys (part 2)

- [ ] 5.1 Write the failing tests: the Service admits each request through `RequestWindows`, reads `round_hold` at the start of each round, writes the GraphQL hold and the halt through `SharedState`, and marks deliveries through `DeliveryMarks`; a stage Job and a runner Job admit through the same windows; a round with the store down exits 75 after a wait of at most 60 seconds, while the router answers 202 and the implement deadline row runs.
  - Verification: `$ uv run devops ci test tests/server/test_service_shared_state.py -n 4`
- [ ] 5.2 Add the settings of the content windows, wire the Service, the router, the stage Job and the runner Job, and add the gauges of the halt and the clock skew.
  - Verification: `$ uv run devops ci test tests/server/test_service_shared_state.py tests/github/test_service_limits.py -n 4`
- [ ] 5.3 Remove `RequestBudget`, its refund, `RoundPause._until`, `service-halt.json`, the `StateRecord` kinds `budget` and `halt`, `DeliveryLRUCache`, `install_request_budget` and the ledger file of the runner Job, with their tests.
  - Verification: `$ ! git grep -n -E "RequestBudget|DeliveryLRUCache|CONST_SERVICE_HALT_FILENAME|install_request_budget" src/ tests/`

## 6. Manifests: the pods send router and sweep (part 2)

- [ ] 6.1 Make the Service pod send `router` and each Job that sends GitHub requests send `sweep`, with the label `valkey-client: "true"` and an egress rule to the store.
  - Verification: `$ uv run devops ci --check --only k8s`

## 7. Behavior: the live check and the alerts (part 2)

- [ ] 7.1 Add `devops k8s valkey-roadmap-check` (perimeter, ACL users, `appendonly`, clock skew, shared window and the write of the sentinel on a new store), and the alerts for `redis_up == 0` for 5 minutes and a missing sentinel with a `promtool test rules` case.
  - Verification: `$ uv run devops ci test tests/commands/k8s/test_valkey_roadmap_check.py tests/prometheus/test_k8s_monitoring_alerting.py -n 4`

## 8. Documents of part 2

- [ ] 8.1 Describe the move of the pods, the removed state files, the alerts and the live check in `docs/CLUSTER.md`, `k8s/README.md`, `README.md` and `docs/SERVICE_PATTERNS.md`.
  - Verification: `$ uv run devops ci --check --only docs`

## Workflow follow-up

- After the merge of part 1, an agent runs `uv run devops k8s push-secrets --only devops/valkey-roadmap-auth --plan`, then the push, and a second agent checks the scenarios of `roadmap-state/store` (SECURITY.md, Agent Steps).
- After the release of part 2, an agent runs the Service and 2 Jobs as the App for 24 hours and comments the shared window and 0 requests outside it on #4563. A week later it comments the count of secondary-limit answers (403 with `retry-after`).
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
