# tool-passthrough-registry Specification

## MODIFIED Requirements

### Requirement: Group tool map
`devops_cli.core.passthrough.GROUP_TOOLS` SHALL map each external-tool command group without per-verb `REGISTRY` entries (`k8s`, `kustomize`, `tf`, `uv`, `test`, and `pipeline`) to the non-empty executable name that the group mirrors, and every mapped group SHALL resolve in the CLI tree via `resolve_devops_argv`.

#### Scenario: Every mapped group resolves and names its tool
- **WHEN** `tests/core/test_passthrough.py` walks each group in `GROUP_TOOLS`
- **THEN** `resolve_devops_argv(group.split())` returns `None` and the mapped tool name is non-empty
