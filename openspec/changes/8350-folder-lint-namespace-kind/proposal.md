# Proposal

## Why

The folder lint of #7899 sends each object that names no namespace to the `set-namespace` function. The real function renames a Namespace to the namespace of its config, and gives that namespace to the subjects of a ClusterRoleBinding. Argo CD does neither, so the lint reads a Namespace with the wrong name (#8350).

## What Changes

- `src/devops_cli/k8s/image_pins.py` keeps a Namespace and a ClusterRoleBinding out of the function. It treats `metadata.annotations` with a null value as an empty mapping. It cites the upstream LICENSE link of the image, and runs the function with `DEFAULT_DOCKER_TIMEOUT_SECONDS` in place of the 30 minute subprocess timeout.
- `tests/k8s/test_image_pins.py` makes the function double answer as the real image did, adds a ClusterRole to the mixed-folder test, and adds a test for a Namespace and a ClusterRoleBinding and a test for null annotations.
- `src/devops_cli/commands/k8s/security_audit.py` states the scope limit in the help of `devops k8s lint`: a custom resource of a kind that the function does not know stays without a namespace. The generated pages and the MCP tool-listing snapshot follow the help.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-lint`: A folder path source keeps the objects that the function would change

## Impact

- Code: `src/devops_cli/k8s/image_pins.py`, `src/devops_cli/commands/k8s/security_audit.py`
- Documents: `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md`, `docs/MCP_TOOLS.md`
- Tests: `tests/k8s/test_image_pins.py`, `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`

## Feasibility

- The premise holds on `origin/main` (2741e4ce4): `_needs_namespace` keeps back an object that names a namespace, and sends every other object.
- The real function answered a `ResourceList` of one object of each kind with the namespace `web`. It renamed the Namespace `orig` to `web`, and set `namespace: web` on a ServiceAccount subject of a ClusterRoleBinding that named `old`. It changed no ClusterRole, CustomResourceDefinition, PersistentVolume, StorageClass, PriorityClass, Node, IngressClass, APIService or ValidatingWebhookConfiguration. It gave no namespace to a custom resource of an unknown kind. The image is the pinned digest, started with `--rm -i --network none --read-only --cap-drop all`.
- The image has no license label. The license text is at <https://github.com/kptdev/krm-functions-catalog/blob/master/LICENSE> (Apache-2.0).

## Existing Tool Considered

The `set-namespace` function of the KRM function catalog (Apache-2.0) stays the tool. The change only narrows what the lint sends to it. The cost of a table of cluster-scoped kinds is larger than the two-kind set that the real run shows.

## Dependencies

None.
