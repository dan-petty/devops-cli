# Tasks

## 1. Give a folder path source the destination namespace

Kind: behavior. Reads: `src/devops_cli/k8s/image_pins.py`, `src/devops_cli/k8s/template.py`, `tests/k8s/test_image_pins.py`, `tests/support/fakes/process.py`, `docs/TESTING.md`, `tests/commands/k8s/test_k8s.py`, `tests/commands/test_k8s_dry_run.py`, `tests/k8s/test_k8s_catalog.py`, `tests/argo/test_image_pins.py`, `tests/commands/test_k8s_manifest_dry_run.py`. Changes: `src/devops_cli/k8s/image_pins.py`, `tests/k8s/test_image_pins.py`, `src/devops_cli/commands/k8s/security_audit.py`.
Adds: `_KPT_BIN`, `_KPT_SET_NAMESPACE_IMAGE`, `_folder_namespace_command`, `_namespace_folder_stream`

- [ ] 1.1 Write `test_a_folder_path_source_sends_its_unnamed_objects_to_kpt_with_the_destination_namespace` in `tests/k8s/test_image_pins.py` first; it fails before the change, because the lint makes no `kpt fn eval` call for a folder path source
  - Verification: `$ uv run devops ci test tests/k8s/test_image_pins.py` fails on the base
- [ ] 1.2 In `src/devops_cli/k8s/image_pins.py`, add the constant `_KPT_BIN` with the value `kpt` and the constant `_KPT_SET_NAMESPACE_IMAGE`, the `set-namespace` function reference pinned by digest. Add `_folder_namespace_command(workdir, config)`, which returns the `kpt fn eval` command of the work directory with that image and the function config. Add `_namespace_folder_stream(stream, workdir, namespace)`: it splits the stream at its document separators, writes each document that holds `apiVersion`, `kind` and no `namespace` to one file in a manifest subfolder of `workdir`, makes no `kpt` call when no document qualifies, writes the function config outside that manifest subfolder, runs the command with `run_subprocess`, `check=False` and `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS`, returns the stream unchanged for a `PlannedProcessResult`, raises `ImagePinError` on a non-zero return code, reads each written document back, and joins the stream in its first order with the documents that it kept unchanged in place. In `_write_application_sources`, call it for a path source when the destination is not None and `is_kustomization(folder)` is false. In `tests/k8s/test_image_pins.py`, write the test above first: it answers the `kpt fn eval` call with `ProcessFake`, and asserts the recorded argv, the namespace of the function config, the documents written for the call, and that the ServiceAccount of `kube-system` and the non-manifest file stay out. Add the cases for a destination with no namespace, which records no call, and for a function image that names a digest (checked with `names_digest` and no raw sha256 literal). In `src/devops_cli/commands/k8s/security_audit.py`, add the folder case to the docstring of `k8s_lint`
  - Verification: `$ uv run devops ci test tests/k8s/test_image_pins.py` passes

## 2. Regenerate the pages of the lint help

Kind: other. Reads: `src/devops_cli/commands/k8s/security_audit.py`, `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md`, `docs/MCP_TOOLS.md`. Changes: `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md`, `docs/MCP_TOOLS.md`.

- [ ] 2.1 Run `uv run devops docs generate` so the generator writes the edited help of `devops k8s lint` into `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md` and `docs/MCP_TOOLS.md`. The docstring of `k8s_lint` is also the description of the MCP tool, so the third page changes with the other two. `uv run devops ci docs` only verifies the pages and writes no line, so it is the check of this group and no writer. Write no line of a page by hand
  - Verification: `$ uv run devops ci docs` passes

## 3. Update the MCP tool-listing snapshot

Kind: other. Reads: `tests/ai/mcp/test_mcp_tool_listing.py`, `src/devops_cli/commands/k8s/security_audit.py`. Changes: `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`.

- [ ] 3.1 Update the description of the tool `k8s_lint` in `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json` with `uv run pytest tests/ai/mcp/test_mcp_tool_listing.py --snapshot-update`, then review the diff. The only changed text is the sentence about a folder path source in the description of `k8s_lint`. Change no other tool entry
  - Verification: `$ uv run devops ci test tests/ai/mcp/test_mcp_tool_listing.py` passes

## 4. Install the pinned kpt in the Static Analysis job

Kind: other. Reads: `.github/workflows/ci.yml`, `src/devops_cli/k8s/image_pins.py`. Changes: `.github/workflows/ci.yml`.

- [ ] 4.1 In `.github/workflows/ci.yml`, add a step to the Static Analysis job before the step `Static Analysis Quality Gate`. The step downloads the kpt release archive for linux amd64 at a pinned version, checks its published SHA-256, puts the `kpt` program in a folder on PATH, and writes a comment that names `_KPT_SET_NAMESPACE_IMAGE` as the holder of the pinned function image. Write the version and the checksum as values of the step
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor` passes

## 5. Prove the folder namespace in the k8s row

Kind: other. Reads: `tests/gate/k8s_checks/destination_namespace.py`, `tests/gate/k8s.py`, `src/devops_cli/k8s/image_pins.py`. Changes: `tests/gate/k8s_checks/destination_namespace.py`.

- [ ] 5.1 In `tests/gate/k8s_checks/destination_namespace.py`, add `check_a_folder_path_source_takes_the_destination_namespace`, `check_a_folder_path_source_keeps_a_cluster_scoped_kind`, `check_a_folder_path_source_processes_duplicate_ids_and_generate_name` and `check_a_folder_path_source_keeps_the_namespace_of_a_network_policy`. Each writes a small environment tree with an Application, a path folder with no kustomization and its objects, runs `write_application_renders` with the real `kpt`, and reads the render `web-0.yaml`. The first case holds a ServiceAccount that names no namespace and a Deployment of namespace `web` that names it, the second holds a ClusterRole, the third holds two ConfigMaps of one name and a Pod with `generateName`, and the fourth holds a NetworkPolicy with no namespace, and run this check by hand: On a host with `kpt` and a container engine, run `uv run devops ci --check --only k8s`. The row prints the count of its cases with no failure, and the count includes the four new cases of `tests/gate/k8s_checks/destination_namespace.py`.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
