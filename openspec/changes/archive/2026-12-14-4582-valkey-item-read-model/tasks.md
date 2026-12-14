# Tasks: Valkey item read model (#4582)

## 1. Read-model writer and webhook integration
- [x] 1.1 Create `src/devops_cli/roadmap/stores/item_read_model.py` using `roadmap_state_tier()` and `RepoRef.valkey_key`
- [x] 1.2 Declare `label: WebhookLabel | None = None` on `GitHubWebhookPayload` in `src/devops_cli/models/webhooks.py`
- [x] 1.3 Wire `write_listing_read_model` into `IncrementalListing.read` and `GitHubRoadmapStore._every_issue`
- [x] 1.4 Wire `update_item_from_webhook` into `_keep_delivery_issue` and `_remember_own_delivery_issue` in `src/devops_cli/server/routes/webhooks.py`

## 2. Valkey ACL, memory plan, and cluster secret sync
- [x] 2.1 Add `~roadmap:v1:item:*`, `~roadmap:v1:items:*`, and `+rename` after `-@dangerous` to `router` in `ROADMAP_STATE_VALKEY_ACL_TEMPLATE`
- [x] 2.2 Record the ~2 MB memory plan line in `k8s/devops/valkey-roadmap/valkey.conf`
- [x] 2.3 Add `router_writes_item_read_model_and_renames_set` ACL scenario and re-record `tests/fixtures/valkey/recorded_acl_exchanges.json` against Valkey 9.2.1
- [x] 2.4 Verify unit tests, ACL contract tests, mypy, ruff, `kube-linter`, and `kubeconform`
- [x] 2.5 Run `devops k8s push-secrets --only devops/valkey-roadmap-auth --plan`, `--rotate`, and confirm a clean follow-up plan and healthy pods
