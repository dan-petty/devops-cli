# Design

## Decisions

- **Split the six dashboards into two `configMapGenerator` entries that share the `generatorOptions`.**: The encoded `kubectl.kubernetes.io/last-applied-configuration` of the one ConfigMap is 260,417 bytes at the base commit and 262,394 bytes at v0.264.1, against the limit of 262,144 bytes, and the two entries encode to 137,194 and 123,525 bytes.
- **Keep the name `grafana-devops-cli-dashboards` for the entry that holds `roadmap-pipeline.json`.**: `openspec/specs/roadmap-pipeline-dashboard/spec.md:10` requires that file in that ConfigMap, and the live object then shrinks in place with no prune.
- **Name the second entry `grafana-devops-cli-dashboards-2` and keep `disableNameSuffixHash: true` on both entries.**: The two entries share the generator options, so the Grafana sidecar finds each ConfigMap by the label `grafana_dashboard: "1"` with no second kustomization, and `openspec/specs/product-monitoring-content/spec.md:9` requires no content hash.
- **Balance the halves by encoded size.**: `devops-cli.json` (50,450 bytes), `roadmap-service-telemetry.json` (62,098 bytes) and `roadmap-pipeline.json` (9,349 bytes) make the larger ConfigMap, and `ai-spend.json`, `devops-ai-rag.json` and `project-metrics.json` make the smaller, so neither half is near the limit and a dashboard that grows moves no file.
- **Add no check on the encoded size in this change.**: No standard tool measures the annotation offline, the project builds no such check (`docs/TESTING.md:76`), and #8041 removed the gate directory; #8336 holds the check.

## Rejected alternatives

- **The sync option `argocd.argoproj.io/sync-options: ServerSideApply=true` on the ConfigMap.**: It covers only the Argo CD path, and `src/devops_cli/commands/k8s/stack_lifecycle.py:1156` applies the stack with `kubectl apply -k`, which is a client-side apply.
- **`kubectl apply -k --server-side` in the deploy of the stack.**: It changes the apply mode of every object that `src/devops_cli/commands/k8s/stack_lifecycle.py:1156` applies, and the homelab Application is outside this repository.
- **A check in `tests/gate/`.**: The directory does not exist, and `docs/TESTING.md:62` records that the `test-tree` row and its count file went with the gate directory (#8041); `docs/TESTING.md:76` states that a check no standard tool expresses is not built.
- **A new `k8s` row of `devops ci`.**: No such row exists: `uv run devops ci --check --only k8s` prints `Unknown check row: 'k8s'. Valid rows: test, lint, ... kube-linter`, and `CONST_CI_CHECK_ROW_NAMES` ends at `kube-linter` (`src/devops_cli/config/constants.py:6122`).
- **Three generator entries.**: Two already leave 124,950 bytes of margin, so a third adds a ConfigMap for no gain.
- **Cut dashboard bytes below the limit.**: The one ConfigMap fits by 1,727 bytes at the base commit, and `b749e89c` added about 1,300 bytes to one dashboard, so the next panel passes the limit again.
- **Give each entry a content name such as `-roadmap` and `-core`.**: It removes the name that `openspec/specs/roadmap-pipeline-dashboard/spec.md:10` requires, and Argo CD must then prune the live object.

## Security

The two ConfigMaps hold the same six dashboard files as the one ConfigMap, and none of them holds a secret: the files are Grafana dashboard JSON. The change adds a ConfigMap object to namespace `monitoring` and no ServiceAccount, no Role and no network path, and the Grafana sidecar loads the same dashboards from the same namespace.
