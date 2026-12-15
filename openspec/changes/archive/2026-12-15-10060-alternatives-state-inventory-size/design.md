# Design

## Decisions
- Pre-extract lower-cased `owner/name` repository slugs (`_deployed_slugs`) and installed package names (`_install_packages`) on `Inventory` and serialize only those compact sets in `SerializedInventory`.
- Strip `.`-separated repo suffixes progressively in `_deployed_slugs` so `.git` URLs and dotted repo names (such as `Chart.js.git`) match both full and stem forms.
- Keep `deployed: str = ""` on `SerializedInventory` as an optional backward-compatible field for legacy state files and direct `Inventory(deployed=...)` callers.

## Rejected alternatives
- Raising `CONST_ROADMAP_PHASE_JSON_MAX_BYTES` above 1 MiB: rejected because unbounded raw `k8s/` text would eventually exceed any fixed cap and bloats phase handoff I/O unnecessarily.
- Excluding `k8s/devops/dashboards` from `inventory_paths`: rejected because other repositories can still have large YAML/JSON trees under `k8s/` or `tf/` and `publish` only ever inspects slugs and installed package names.
