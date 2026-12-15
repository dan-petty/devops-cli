# Proposal: #10060

## Why
Cluster `devops-cli-alternatives-devops-cli-*` Workflow pods failed repeatedly (triggering `KubePodPhaseFailed`, #10060) with:

`Could not check for alternatives: The file 'state.json' holds more than 1048576 bytes`

`SerializedInventory.from_inventory` serialized the raw concatenated text of all files under `inventory_paths` (`k8s/`, `.devcontainer/`, etc.) into `state/state.json`. Once `k8s/` grew to 1,176,691 bytes (mostly Grafana dashboard JSONs and `k8s/README.md`), `state.json` exceeded `CONST_ROADMAP_PHASE_JSON_MAX_BYTES` (1,048,576 bytes), causing `publish_alternatives` to reject every run.

## What Changes
- Extract deployed repository slugs (`_deployed_slugs`) and installed package names (`_install_packages`) on `Inventory` and expose them via `deployed_slugs` and `installed_packages`.
- Serialize `installed` and `slugs` in `SerializedInventory.from_inventory` instead of dumping raw `deployed` file text into `state/state.json`, shrinking the serialized inventory from ~1.24 MiB to ~14 KiB on `dan-petty/devops-cli`.
- Keep optional `deployed` fallback on `SerializedInventory.to_inventory` and `Inventory._names_tool` for backward compatibility.

## Capabilities

### Modified Capabilities
- `roadmap-alternatives`: Require phased `state/state.json` serialization to store extracted inventory slugs and installed packages rather than raw deployed file text.

## Impact
- Restores all `devops-cli-alternatives` Argo Workflow pods on repositories whose `k8s/` tree exceeds 1 MiB.
- Preserves identical `Inventory.uses` detection for container images, charts, workflow references, `.git` URLs, and package install commands.

## Feasibility
Verified against live cluster Loki logs (10+ consecutive `state.json holds more than 1048576 bytes` failures on `devops-cli-alternatives-devops-cli-*` pods) and measured locally (`deployed = 1,236,752 bytes` vs extracted `slugs + installed = 13,914 bytes`).

## Existing Tool Considered
No external tool applies; this is an internal Pydantic serialization fix inside `src/devops_cli/roadmap/inventory.py` and `src/devops_cli/roadmap/alternatives_phases.py` (cost: ~15 minutes, zero new dependencies).
