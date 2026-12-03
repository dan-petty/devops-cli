# Tasks

## 1. Give a folder path source the destination namespace

Kind: behavior. Reads: `src/devops_cli/k8s/image_pins.py`, `src/devops_cli/k8s/template.py`, `tests/k8s/test_image_pins.py`, `tests/support/fakes/process.py`, `docs/TESTING.md`, `tests/commands/k8s/test_k8s.py`, `tests/commands/test_k8s_dry_run.py`, `tests/k8s/test_k8s_catalog.py`, `tests/argo/test_image_pins.py`, `tests/commands/test_k8s_manifest_dry_run.py`. Changes: `src/devops_cli/k8s/image_pins.py`, `tests/k8s/test_image_pins.py`, `src/devops_cli/commands/k8s/security_audit.py`.
Adds: `_SET_NAMESPACE_IMAGE`, `_function_command`, `_namespace_folder_stream`

- [ ] 1.1 Run the function image once by hand on a host with `docker` or `podman` and the `ResourceList` of the design: one ServiceAccount with no namespace, one ClusterRole, one ServiceAccount of `kube-system`, one Pod with `generateName`, and the function config namespace `web`. Write the answer into the pull request. Stop and return the item when the first ServiceAccount has no `metadata.namespace: web`, or the ClusterRole has one, or the answer names an error
  - Verification: the answer that the pull request holds shows `web` on the first ServiceAccount and on the Pod, `kube-system` on the second ServiceAccount and no namespace on the ClusterRole
- [ ] 1.2 Write `test_a_folder_path_source_sends_its_unnamed_objects_to_the_namespace_function` in `tests/k8s/test_image_pins.py` first; it fails before the change, because the lint makes no container call for a folder path source
  - Verification: `$ uv run devops ci test tests/k8s/test_image_pins.py` fails on the base
- [ ] 1.3 In `src/devops_cli/k8s/image_pins.py`, add the constant `_SET_NAMESPACE_IMAGE`, the `set-namespace` image of the function catalog pinned by digest. Add `_function_command(engine)`, which returns the engine command `run --rm -i --network none --read-only --cap-drop all <image>`. Add `_namespace_folder_stream(stream, namespace)`: it finds the engine with `shutil.which` for `docker` and then `podman` and raises `ImagePinError` that names both when it finds none, splits the stream into documents with the YAML parser of the module, builds a `ResourceList` whose items are the documents that hold `apiVersion` and `kind` and no `metadata.namespace` and whose function config is a ConfigMap with `data.namespace`, makes no call when no item qualifies, runs the command with `run_subprocess`, `input` set to the list, `check=False` and `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS`, returns the stream unchanged for a `PlannedProcessResult`, raises `ImagePinError` with the command and the error output on a non-zero return code or on a result of severity `error`, and joins the stream in its first order with the answered items in place of the sent ones. In `_write_application_sources`, call it for a path source when the destination is not None and `is_kustomization(folder)` is false. In `tests/k8s/test_image_pins.py`, answer the call with `ProcessFake` and assert the recorded argv, the function config namespace, the items of the list, and that the ServiceAccount of `kube-system` and the non-manifest file stay out and in place. Add the cases for a destination with no namespace, which records no call, for two ConfigMaps of one name and a Pod with `generateName`, which stay three items, for a missing engine, for a failed call, and for an image reference that names a digest (checked with `names_digest` and no raw sha256 literal). In `src/devops_cli/commands/k8s/security_audit.py`, add the folder case to the docstring of `k8s_lint`
  - Verification: `$ uv run devops ci test tests/k8s/test_image_pins.py` passes

## 2. Regenerate the pages of the lint help

Kind: other. Reads: `src/devops_cli/commands/k8s/security_audit.py`, `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md`, `docs/MCP_TOOLS.md`. Changes: `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md`, `docs/MCP_TOOLS.md`.

- [ ] 2.1 Run `uv run devops docs generate` so the generator writes the edited help of `devops k8s lint` into `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md` and `docs/MCP_TOOLS.md`. The docstring of `k8s_lint` is also the description of the MCP tool, so the third page changes with the other two. `uv run devops ci docs` only verifies the pages and writes no line. Write no line of a page by hand
  - Verification: `$ uv run devops ci docs` passes

## 3. Update the MCP tool-listing snapshot

Kind: other. Reads: `tests/ai/mcp/test_mcp_tool_listing.py`, `src/devops_cli/commands/k8s/security_audit.py`. Changes: `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`.

- [ ] 3.1 Update the description of the tool `k8s_lint` in `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json` with `uv run pytest tests/ai/mcp/test_mcp_tool_listing.py --snapshot-update`, then review the diff. The only changed text is the sentence about a folder path source in the description of `k8s_lint`. Change no other tool entry
  - Verification: `$ uv run devops ci test tests/ai/mcp/test_mcp_tool_listing.py` passes

## 4. Prove the folder namespace with the real function

Kind: other. Reads: `src/devops_cli/k8s/image_pins.py`, `docs/TESTING.md`. Changes: none.

- [ ] 4.1 On a host with `docker` or `podman`, write a small environment tree with an Application whose destination namespace is `web` and a path folder with no kustomization that holds a ServiceAccount `web` with no namespace, a NetworkPolicy with no namespace, a ClusterRole and a Deployment of namespace `web` that names the ServiceAccount. Run `uv run devops k8s lint --k8s-dir <tree>`. The lint reports no `non-existent-service-account` and no `non-isolated-pod` for the folder. Write the command and its output into the pull request
  - Verification: the output that the pull request holds shows exit code 0 and no finding of the two checks for the folder
