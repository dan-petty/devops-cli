# Design

## Decisions
- Remove `--interval` / `-i`, `HELP.k8s.interval`, and the `"interval"` MCP deny entry on `("k8s", "pods")`, then regenerate `docs/commands/k8s.md`.

## Rejected alternatives
- Implement polling on `--interval`: rejected because `--watch` already streams Kubernetes watch events and `#8561` specifies deleting the dead option.
