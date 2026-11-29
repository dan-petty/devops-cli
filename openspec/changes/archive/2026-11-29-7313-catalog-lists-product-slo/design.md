# Design

## Decisions
- Read SLO specs from two roots: `<tree>/devops/monitoring/slos` first, then `<product_root>/monitoring/slos` from `resolve_product_root()`.
- When both roots define an SLO for the same `(service, name)` pair, keep the environment tree spec so clusters can tune product objectives as permitted by `docs/guidelines/sre.md`.
- Validate unknown services strictly for tree specs (`CatalogError`), and skip product specs whose service is absent from the environment tree's `catalog.toml` so partial environments do not fail.
- Expose a relative root-labelled `source` (`tree:devops/monitoring/slos/<file>` or `product:monitoring/slos/<file>`) in JSON and in a `Source` Markdown column so `CATALOG.md` stays machine-independent.
- Warn on stderr only when neither SLO root holds any `.yaml` spec, naming both paths.

## Rejected alternatives
- Adding `--product-dir` to `devops k8s catalog`: unnecessary CLI surface because `resolve_product_root()` matches `devops grafana` automatically.
- Failing on `(service, name)` duplicates across roots: blocks environment overrides of product SLOs.
