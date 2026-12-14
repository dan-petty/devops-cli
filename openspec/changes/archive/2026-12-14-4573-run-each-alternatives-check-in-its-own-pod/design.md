# Design

## Decisions

1. **WorkflowTemplate `roadmap-alternatives` mirrors `roadmap-resolve` and `roadmap-stage`:** The template runs in namespace `devops` with `activeDeadlineSeconds: 3600`, `ttlStrategy` (`secondsAfterSuccess: 3600`, `secondsAfterFailure: 691200`), `podGC: {strategy: OnWorkflowSuccess}`, semaphore `research` from `roadmap-limits`, per-item mutex `alternatives-{{workflow.parameters.lock}}-{{workflow.parameters.item}}`, and `retryStrategy` retrying only exit code 75. No clone step and no repository volume exist in the template.
2. **Token isolation with `app-token` init container and `ServiceRow.ALTERNATIVES` permissions:** The init container mounts only `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` and runs `devops gh app-token --app service --row alternatives --repo {{workflow.parameters.repo}} --write /token/github-token`. The main container mounts no App private key and reads `/token/github-token` through `DEVOPS_CLI_ROADMAP_ALTERNATIVES_GITHUB_TOKEN_FILE`. `alternatives_cmd` also scopes `token_permissions_scope(permissions_for_row(ServiceRow.ALTERNATIVES))` so direct runs with the App key request only `ServiceRow.ALTERNATIVES`.
3. **Fire-and-forget Workflow submission in `_run_alternatives_adapter`:** The Service row checks repository visibility, selects due items with `select_items`, records coverage gauges, runs `sync_alternatives_round`, deletes any ended Workflow with the same deterministic name (`RepoRef.unit_name(ServiceRow.ALTERNATIVES, body_hash_of(item.body), item.number)`), creates one `roadmap-alternatives` Workflow per selected item, recovers from 409 (`ClusterJobExistsError`), and returns without waiting or calling a model.
4. **Shallow depth-1 clone on demand for `--job-item`:** Because `read_inventory` reads deployed paths only from a local checkout, `--job-item` without `--source` makes a temporary depth-1 clone of the repository at HEAD after confirming the item is still selected, and reads deployed inventory paths from that clone.
5. **Dedicated SearXNG egress policy and `sweep` Valkey ACL:** NetworkPolicy `searxng-alternatives-clients` admits `app.kubernetes.io/name: devops-cli-job` with `app.kubernetes.io/component: roadmap-alternatives` to namespace `research` on TCP 8080. Labels `browser-client: "true"` and `valkey-client: "true"` reuse `browser-check-client` and the Valkey egress policy; the pod connects to `valkey-roadmap` as ACL user `sweep` for brain digests and shared GitHub request windows.

## Rejected alternatives

- **Wait for Workflows in the Service row:** Holding the Service thread for up to 3600 s blocks rollouts and gains no result because the pod writes its own record, verdict block, and comment.
- **Read deployed inventory paths through `RoadmapStore`:** `RoadmapStore` exposes only the SBOM, not arbitrary repository files.
- **Reuse `--item` in the pod:** `--item` forces a check even when the item is already current; `--job-item` checks only when the round selection still selects the item.
- **Mount the GitHub App private key in the main container:** Violates ADR 0059 because the container that runs the model would hold the App key.
- **Extend `searxng-clients`:** That policy selects `app.kubernetes.io/name: roadmap-service` and cannot match `devops-cli-job` pods.
