# Tasks

## 1. Filter the CRD documents of the renders folder

Kind: behavior. Reads: `src/devops_cli/k8s/image_pins.py`, `tests/k8s/test_image_pins.py`, `.kube-linter.yaml`, `tests/argo/test_image_pins.py`, `tests/commands/k8s/test_k8s.py`, `tests/k8s/test_k8s_catalog.py`. Changes: `src/devops_cli/k8s/image_pins.py`, `tests/k8s/test_image_pins.py`.
Adds: `config_checks_kind`, `drop_custom_resource_definitions`

- [ ] 1.1 In `tests/k8s/test_image_pins.py`, write `test_drop_custom_resource_definitions_removes_the_kind_and_counts_it` (a file with a Deployment and a CustomResourceDefinition keeps the Deployment text and returns 1; a file with only a CRD is deleted), and `test_drop_custom_resource_definitions_keeps_the_kind_that_the_config_checks` (a config with a custom check whose scope objectKinds names the kind keeps every document and returns 0). Both fail first
  - Verification: `$ uv run devops ci test tests/k8s/test_image_pins.py` fails on the base
- [ ] 1.2 In `src/devops_cli/k8s/image_pins.py` add `config_checks_kind(config, kind)`, which reads `customChecks[].scope.objectKinds` of the config file with the safe YAML loader and returns False for a missing or invalid file. Add `drop_custom_resource_definitions(renders, config)`, which splits each file of the folder on `---` lines, drops the chunks whose parsed `kind` is `CustomResourceDefinition`, rewrites a file only when it dropped a chunk, deletes a file with no document left, and returns the dropped count. It returns 0 and touches nothing when `config_checks_kind` is true
  - Verification: `$ uv run devops ci test tests/k8s/test_image_pins.py` passes

## 2. Give the tree lint its limit, filter and report

Kind: behavior. Reads: `src/devops_cli/commands/k8s/security_audit.py`, `src/devops_cli/security/kubelinter.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/lang/en/messages.py`, `tests/commands/k8s/test_k8s.py`, `tests/roadmap/implement/test_roadmap_implement_amend.py`. Changes: `src/devops_cli/config/defaults.py`, `src/devops_cli/security/kubelinter.py`, `src/devops_cli/commands/k8s/security_audit.py`, `src/devops_cli/lang/en/messages.py`, `tests/commands/k8s/test_k8s.py`.
Adds: `DEFAULT_K8S_TREE_LINT_TIMEOUT_SECONDS`

- [ ] 2.1 In `tests/commands/k8s/test_k8s.py` write first: a test that a tree with a Deployment and a CustomResourceDefinition gives kube-linter a folder with only the Deployment, the skipped count 1 and a wall-time line; a test that a CRD-scoped custom check keeps the document; a test that the kube-linter request of the tree has `limits.wall_seconds` 900.0 and a TARGET request has 300.0; a test that a timed out answer exits 1 with `timed out after 900 s` and the tree root in the output; a test that three sources give one kube-linter request with three files; a test that two CRDs in three sources give the skipped count 2. Update `test_k8s_lint_of_the_tree_lints_the_build_of_each_application` only where its output changes
  - Verification: `$ uv run devops ci test tests/commands/k8s/test_k8s.py` fails on the base
- [ ] 2.2 Add `DEFAULT_K8S_TREE_LINT_TIMEOUT_SECONDS: float = 900.0` to `src/devops_cli/config/defaults.py`. Give `run_kubelinter_scan` in `src/devops_cli/security/kubelinter.py` a keyword `timeout` that it passes to `scanner.scan`, with the default `DEFAULT_SECURITY_SCANNER_TIMEOUT_SECONDS`. In `k8s_lint` of `src/devops_cli/commands/k8s/security_audit.py`, call `drop_custom_resource_definitions(renders, config)` after `write_application_renders`, print the skipped count, pass the 900 s limit and the root to `_kube_lint`, and print the wall time of the run with `time.monotonic`. On a status other than `ran` in the tree run, print a message that holds the status, the reason and the root. Add the messages to `src/devops_cli/lang/en/messages.py`. A TARGET lint passes no timeout and so keeps 300 s
  - Verification: `$ uv run devops ci test tests/commands/k8s/test_k8s.py` passes

## 3. Update the docstring and the generated documents

Kind: other. Reads: `src/devops_cli/commands/k8s/security_audit.py`, `docs/commands/k8s.md`, `tests/commands/k8s/test_k8s.py`, `tests/commands/test_k8s_dry_run.py`, `tests/commands/test_k8s_manifest_dry_run.py`. Changes: `src/devops_cli/commands/k8s/security_audit.py`, `docs/CLI_REFERENCE.md`, `docs/MCP_TOOLS.md`, `docs/commands/k8s.md`, `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`.

- [ ] 3.1 Edit the docstring of `k8s_lint` in `src/devops_cli/commands/k8s/security_audit.py`: say that the tree lint removes CustomResourceDefinition documents unless the config checks that kind, runs once with a 900 s wall limit, and prints the skipped count and the wall time. Regenerate `docs/CLI_REFERENCE.md`, `docs/MCP_TOOLS.md`, `docs/commands/k8s.md` and the MCP tool listing snapshot so they match the docstring
  - Verification: `$ uv run devops ci docs` passes
- [ ] 3.2 Edit `docs/CLI_REFERENCE.md`, `docs/MCP_TOOLS.md` and `docs/commands/k8s.md` through the generator, so they hold the new docstring of `k8s lint`, and run `uv run devops docs generate`
  - Verification: `$ uv run devops ci docs` passes

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
