# Tasks

## 1. Keep a Namespace and a ClusterRoleBinding out of the function

Kind: behavior. Reads: `src/devops_cli/k8s/image_pins.py`, `tests/k8s/test_image_pins.py`. Changes: `src/devops_cli/k8s/image_pins.py`, `tests/k8s/test_image_pins.py`.
Adds: `_KINDS_THE_FUNCTION_CHANGES`

- [x] 1.1 Write first in `tests/k8s/test_image_pins.py` the function double that answers as the real image did, `test_a_folder_cluster_object_that_the_function_changes_is_never_sent_to_it`, `test_a_folder_object_with_null_annotations_goes_to_the_function`, and a ClusterRole in the mixed-folder test
  - Verification: `$ uv run devops ci test tests/k8s/test_image_pins.py` fails on the base
- [x] 1.2 In `src/devops_cli/k8s/image_pins.py`, keep a Namespace and a ClusterRoleBinding out of `_needs_namespace`, read null `annotations` as an empty mapping, cite the LICENSE link of the image, and run the function with `DEFAULT_DOCKER_TIMEOUT_SECONDS`
  - Verification: `$ uv run devops ci test tests/k8s/test_image_pins.py` passes

## 2. State the scope limit and regenerate the pages

Kind: other. Reads: `src/devops_cli/commands/k8s/security_audit.py`, `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md`, `docs/MCP_TOOLS.md`. Changes: `src/devops_cli/commands/k8s/security_audit.py`, `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md`, `docs/MCP_TOOLS.md`, `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`.

- [x] 2.1 Run `uv run devops docs generate`, then update the MCP tool-listing snapshot with `--snapshot-update` and review that only the `k8s_lint` description changes
  - Verification: `$ uv run devops ci docs` passes
