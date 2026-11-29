# Proposal: #7313

## Why
`devops k8s catalog` reads Sloth SLO specs only from `<tree>/devops/monitoring/slos`. Because product specs live in `k8s/devops/monitoring/slos` of `devops-cli` and an environment repository holds no `devops/` folder, cataloging an environment tree lists no product SLOs and warns.

## What Changes
- Extend `_load_and_join_slos` and `build_catalog` in `src/devops_cli/k8s/catalog.py` to read both `<tree>/devops/monitoring/slos` and `k8s/devops/monitoring/slos` via `resolve_product_root()`, with tree specs overriding matching `(service, name)` pairs from the product base.
- Add `source` (`tree:devops/monitoring/slos/<file>` or `product:monitoring/slos/<file>`) to `SloSummary`, JSON output, and the Markdown `## SLOs` table (`Source` column).
- Warn on stderr only when both SLO roots contain no spec (`has_slo_specs`), naming both paths.
- Update `HELP.k8s.catalog`, `k8s/README.md`, and regenerated CLI docs.

## Capabilities
- `k8s-service-catalog`: Include product SLO specs alongside environment overrides, record SLO source paths, warn only when both roots lack specs, and document both SLO roots.

## Impact
- `src/devops_cli/k8s/catalog.py`
- `src/devops_cli/commands/k8s/catalog.py`
- `src/devops_cli/lang/en/messages.py`
- `src/devops_cli/lang/en/help.py`
- `k8s/README.md`, `docs/commands/k8s.md`, `docs/CLI_REFERENCE.md`
- `tests/k8s/test_k8s_catalog.py`

## Feasibility
`resolve_product_root()` already resolves the product base `k8s/devops` from the current repository, matching `devops grafana dashboards` (`src/devops_cli/commands/grafana.py`).

## Existing Tool Considered
No searched tool merges product repository and environment-tree Sloth SLO specs into `CATALOG.md`. Extending `_load_and_join_slos` and `SloSummary` reuses `load_slo_specs` and `resolve_product_root()` (~15k tokens, 1 hour).
