# Design: #5227

## Architecture & Decisions

1. **Read Pass-Through Commands (`validate`, `list`, `show`, `status`, `instructions`)**:
   - Each command is declared on `app` in `src/devops_cli/commands/openspec.py` with `context_settings={"allow_extra_args": True, "ignore_unknown_options": True}`, `@dry_run_class("no-external-request")`, and typed upstream flags matching `@fission-ai/openspec` `2.3.0`.
   - At runtime, `_run_openspec_read` checks `dry_run or is_dry_run()` first (rendering the planned `PlannedRequest` without launching any subprocess), resolves the checkout root via `_checkout_root()`, enters `isolated_openspec(root)`, invokes `tool.run(args, root)`, forwards `stdout`/`stderr` verbatim, and preserves `returncode`.
   - Matching entries live in `src/devops_cli/core/passthrough.py` (`REGISTRY["openspec validate"]`, etc.) with `runner=OpenSpecTool.run` and `mode="read"`.

2. **`devops openspec update` Replacing `regenerate`**:
   - Replaces `@app.command("regenerate")` with `@app.command("update")` while preserving the custom isolated profile setup and `version_problem` version guard before calling `tool.run(("update", "--force", ...), root)`.
   - `openspec regenerate` is removed and added to `src/devops_cli/core/usage_hints.yaml` pointing to `devops openspec update`, alongside `openspec check -> devops openspec validate --all --strict`.

3. **`devops openspec archive` Flag Handling**:
   - `archive_commands` and `plan_archive` accept `skip_specs` and `json_output`, always retaining `--yes` and running `openspec validate --all --strict` afterward.
   - `--no-validate` is refused immediately with exit 2 and a clear error naming post-archive validation (`openspec validate --all --strict`).

4. **MCP Read-Only Exposure**:
   - `CONST_MCP_EXPOSURE_TABLE` exposes `("openspec", "list")` and `("openspec", "validate")` with `read_only=True`. `_PATH_PARAM_RESTRICTIONS` omits `store` so remote tool callers operate solely on the workspace checkout.
