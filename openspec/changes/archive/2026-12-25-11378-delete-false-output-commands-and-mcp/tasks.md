# Tasks

## 1. Delete the false-output modules, commands and MCP items

Kind: other.

- [x] 1.1 Delete the directories and files `src/devops_cli/ai/spec/`, `src/devops_cli/ai/diagram.py`, `src/devops_cli/ai/chaos/` and `src/devops_cli/commands/ai_chaos.py`.
  Verification: `$ test ! -e src/devops_cli/ai/spec && test ! -e src/devops_cli/ai/diagram.py && test ! -e src/devops_cli/ai/chaos && test ! -e src/devops_cli/commands/ai_chaos.py`
- [x] 1.2 In `src/devops_cli/commands/ai.py`, remove the command `spec` (`spec_verify_cmd`), the command `diagram` (`diagram_cmd`), the registration `app.command("chaos-model", ...)` and the import of `run_chaos_model_cmd`. In `src/devops_cli/commands/config.py`, remove the command `audit-stream` (`audit_stream`).
  Verification: `$ ! git grep -n -E 'audit-stream|ai chaos-model|ai diagram|ai spec\b|devops_cli\.ai\.(spec|diagram|chaos)|commands\.ai_chaos' -- src/devops_cli/commands`
- [x] 1.3 In `src/devops_cli/core/audit.py`, delete `stream_audit_records` and keep `record_audit_event` and `_resolve_audit_log_dest`. In `src/devops_cli/ai/ai_plans.py`, delete `plan_ai_chaos_model`.
  Verification: `$ ! git grep -n -E 'stream_audit_records|plan_ai_chaos_model' -- src`
- [x] 1.4 In `src/devops_cli/config/constants.py`, delete the two rows `("ai", "chaos-model")` and `("ai", "diagram")` of `CONST_MCP_EXPOSURE_TABLE`. In `src/devops_cli/ai/mcp/path_confinement.py`, delete the row `"ai_diagram"` of `PATH_CONFINEMENTS`. In `src/devops_cli/ai/mcp/server.py`, delete the resources `resource://tf/cost/latest` and `resource://k8s/logs/recent` with the functions `get_tf_cost_latest_resource` and `get_k8s_logs_recent_resource`.
  Verification: `$ ! git grep -n -E 'ai_diagram|ai_chaos_model|resource://tf/cost/latest|resource://k8s/logs/recent|get_tf_cost_latest_resource|get_k8s_logs_recent_resource' -- src`
- [x] 1.5 In `src/devops_cli/lang/en/help.py`, delete the entries that only the deleted commands used: `chaos_mode`, `chaos_latency_ms` and `chaos_error_rate` of `HELP.options` (`:64-68`); `prompt` of `HELP.options`, which only `ai chaos-model` read; `verify_spec`, `spec_path`, `diagram`, `diagram_type` and `chaos_model` of `HELP.ai` (`:145-167`); and `HELP.config.destination` (`:2948`). In `src/devops_cli/config/constants.py`, delete `CONST_SPECS_DIR_NAME` and `CONST_SPECS_DIR_PATH`, which only `ai/spec/verifier.py` read. `HELP.options.fallback_provider` and `HELP.options.fallback_model` stay: `devops ai failover` uses them at `src/devops_cli/commands/ai_controller.py:92` and `:96`. In `src/devops_cli/ai/knowledge_base/it_domains/topics/model_governance_routing_and_curation.md`, delete the line `devops ai chaos-model --fallback-model qwen2.5-coder:14b --mode latency` of the bash block at line 146 and its comment at line 145.
  Verification: `$ ! git grep -n -E 'chaos_mode|chaos_latency_ms|chaos_error_rate|HELP\.(ai\.(diagram|diagram_type|spec_path|verify_spec|chaos_model)|config\.destination)|ai chaos-model' -- src`

## 2. Delete the tests of the deleted code

Kind: other.

- [x] 2.1 Delete the test package `tests/ai/spec/`, `tests/ai/test_ai_diagram.py` and `tests/telemetry/test_ai_chaos_model.py`. In `tests/core/test_audit_stream.py` and `tests/core/test_audit_logger.py`, drop the cases that call `stream_audit_records` and keep the cases of `record_audit_event` and `_resolve_audit_log_dest`.
  Verification: `$ uv run pytest -n 4 tests/core/test_audit_stream.py tests/core/test_audit_logger.py`
- [x] 2.2 Drop the entries of the deleted commands from the command registries of the tests: `"ai chaos-model"`, `"ai diagram"` and `"ai spec"` in `tests/commands/test_cli_format_adoption.py`, whose count at `:192` and in the docstring at `:190` goes from 125 to 122; the entries and imports of `diagram_cmd` and `spec_verify_cmd` in `tests/commands/test_ai_local_dry_run.py`; the `ai chaos-model` entries in `tests/commands/test_ai_model_gateway_dry_run.py`; the `audit-stream` cases in `tests/commands/test_config_cmd.py`, `tests/commands/test_config_commands.py` and `tests/commands/test_config_workspace_docs_dry_run.py`, keeping their `auth-headless` cases.
  Verification: `$ uv run pytest -n 4 tests/commands/test_cli_format_adoption.py tests/commands/test_ai_local_dry_run.py tests/commands/test_ai_model_gateway_dry_run.py tests/commands/test_config_cmd.py tests/commands/test_config_commands.py tests/commands/test_config_workspace_docs_dry_run.py`
- [x] 2.3 Drop `"ai_diagram"` and `"ai_chaos_model"` from the literal tool list of `tests/ai/mcp/test_mcp_tool_registry.py`. In `tests/ai/mcp/test_tf_cost_tools.py`, delete the test of `get_tf_cost_latest_resource` and keep the test of `tf_cost_breakdown`. In `tests/ai/mcp/test_mcp_prompts_and_resources.py`, compare the whole set of resources, so that the test fails while a deleted resource is registered. In `tests/docs/test_docs_source_argv_collector.py`, change the floor of collected argv lists from 18 to 16, because the two deleted resources held two of the 19 lists (#7803 did the same). Update the tool listing snapshot with `uv run pytest tests/ai/mcp/test_mcp_tool_listing.py --snapshot-update`, then read `git diff -- tests/ai/mcp/__snapshots__/test_mcp_tool_listing/` and confirm that only these two tools left.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp tests/docs/test_docs_source_argv_collector.py`
- [x] 2.4 Delete the rows `"tests/ai/spec/test_ai_spec.py"`, `"tests/ai/test_ai_diagram.py"` and `"tests/telemetry/test_ai_chaos_model.py"` of `tests/module_durations.json`. #11378 exempts only `CHANGELOG.md` and `docs/agent/archive/`, so the census over `tests` must find no deleted name. The next run of the `test-durations` workflow writes the file from the JUnit reports of the shards, and a deleted test module has no report, so it writes no row for these three modules.
  Verification: `$ ! git grep -n -E 'tests/(ai/spec|ai/test_ai_diagram|telemetry/test_ai_chaos_model)' -- tests`

## 3. Regenerate the generated documents

Kind: other.

- [x] 3.1 Run `uv run devops docs generate` and commit the four generated pages that change: `docs/CLI_REFERENCE.md`, `docs/MCP_TOOLS.md`, `docs/commands/ai.md` and `docs/commands/config.md`. Do not edit them by hand: they are generated from `src/devops_cli/commands/` and `src/devops_cli/ai/mcp/server.py`. `docs-check` also reads the living specs, so it passes only after the archive.
  Verification: `$ ! git grep -n -E 'audit-stream|ai_diagram|ai_chaos_model|ai chaos-model|ai diagram|ai spec\b' -- docs ':(exclude)docs/agent/archive'`

## 4. Specs and the census of the deleted names

Kind: other.

- [x] 4.1 In `openspec/specs/lint-nesting-cap/spec.md`, correct the Purpose sentence so that it reads "and with no nesting figure in `devops scan complexity`." Archive seeds a Purpose only into a spec that does not exist yet and ignores the `## Purpose` of a delta for a spec that exists, so this sentence is edited in the spec file. Do not edit a requirement of the three target specs: the delta `specs/lint-nesting-cap/spec.md` of this change carries the REMOVED requirement, and the deltas of `command-dry-run-class` and `docs-site` carry the changed and removed requirements of those specs. A hand edit of a target requirement would make its delta invalid.
  Verification: `$ uv run pre-commit run openspec-validate --all-files`
- [x] 4.2 Run the census of the deleted names over `src`, `tests` and `docs`, and remove each remaining match. The census over `openspec/specs` runs after the archive, as the bullet of Workflow follow-up gives it: the target specs still name a deleted item until `openspec archive` applies the MODIFIED and REMOVED deltas of this change, and a hand edit of a target requirement would make its delta invalid. Two places keep a deleted name and stay unchanged: `CHANGELOG.md` and `docs/agent/archive/`. Task 2.4 deletes the rows of the three deleted test modules from `tests/module_durations.json`.
  Verification: `$ ! git grep -n -E 'audit-stream|stream_audit_records|devops_cli\.ai\.(spec|diagram|chaos)|ai_diagram|ai_chaos_model|resource://tf/cost/latest|resource://k8s/logs/recent|ai chaos-model|ai diagram|ai spec\b' -- src tests docs ':(exclude)docs/agent/archive'`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11378-delete-false-output-commands-and-mcp`. Then run `uv run pre-commit run docs-check --all-files --hook-stage manual`, and run the census of the deleted names over `openspec/specs` and stop when it prints a line: `! git grep -n -E 'audit-stream|stream_audit_records|devops_cli\.ai\.(spec|diagram|chaos)|ai_diagram|ai_chaos_model|resource://tf/cost/latest|resource://k8s/logs/recent|ai chaos-model|ai diagram|ai spec\b' -- openspec/specs`. The archive applies the deltas of `command-dry-run-class`, `docs-site` and `lint-nesting-cap`, so the five matches in the removed and changed requirements leave the specs with the archive; the Purpose edit of task 4.1 removes the sixth.
- Pending an agent: after the merge, run the census of the deleted names over `openspec/specs` on `origin/main` and stop when it prints a line: `! git grep -n -E 'audit-stream|stream_audit_records|devops_cli\.ai\.(spec|diagram|chaos)|ai_diagram|ai_chaos_model|resource://tf/cost/latest|resource://k8s/logs/recent|ai chaos-model|ai diagram|ai spec\b' -- openspec/specs`. Also run `uv run devops config audit-stream https://example.com/logs`, `uv run devops ai spec does-not-exist.md`, `uv run devops ai diagram` and `uv run devops ai chaos-model`, and run `uv run devops mcp tools`. Post in one comment on #11378 that each of the four commands reports an unknown command, and that the tool list of `devops mcp tools` holds neither `ai_diagram` nor `ai_chaos_model`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
- The commands that stay and get a fix are the other parts of #11311; this change repairs none of them.
