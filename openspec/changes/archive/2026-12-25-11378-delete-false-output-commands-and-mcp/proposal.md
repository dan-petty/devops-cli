# Proposal

## Why

Four commands and two MCP resources of the CLI print a result that they did not measure (#11378). The output looks real, so a person or an agent acts on it. Each of the six items is confirmed in this checkout (`openspec --version` 2.4.1, Python 3.15.3, `main` at `febd6954a`):

- `devops config audit-stream <url>`: `stream_audit_records` (`src/devops_cli/core/audit.py:103-118`) counts the non-empty lines of the local audit file and never opens `destination_url`. The command prints `Streamed <n> audit record(s) → <url>` (`src/devops_cli/commands/config.py:767-776`). No collector receives a record.
- `devops ai spec <file>`: `verify_architecture_spec` (`src/devops_cli/ai/spec/verifier.py:86-100`) reads no spec file. It checks every file under `src/` for the three names `telnetlib`, `cgi` and `pipes`. `uv run --no-sync devops ai spec does-not-exist.md` printed `✓ Architecture specification verified: 1143 invariants satisfied.` and exited 0.
- `devops ai diagram` and MCP `ai_diagram`: `generate_architecture_diagram` and `generate_threat_diagram` (`src/devops_cli/ai/diagram.py:30`, `:80`) return a fixed list of Mermaid lines (`:46` `flowchart TD`, `:83` `flowchart LR`). A change of the code does not change the diagram.
- `devops ai chaos-model` and MCP `ai_chaos_model`: `ModelChaosInjector.execute` (`src/devops_cli/ai/chaos/injector.py:208`) dispatches each fault to `_execute_fallback_recovery` (`:80`), which calls only `_invoke_model_fallback` (`:55`) with `config.fallback_provider` and `config.fallback_model` (`:64-72`). A `client.chat` call appears only in that fallback function, so the reported recovery measures no request to the primary model.
- MCP `resource://tf/cost/latest`: `src/devops_cli/ai/mcp/server.py:312-318` runs `tf cost breakdown . --mock --json`. `git grep -n '"--mock"' -- src/devops_cli/ai/mcp/server.py` prints line 316. The costs are invented.
- MCP `resource://k8s/logs/recent`: `src/devops_cli/ai/mcp/server.py:321-327` passes `{}` as the pod name to `devops k8s logs`, so the resource can only fail.

The refine round of #11311 chose deletion for each of the six items. #11378 is part 1 of 8 of #11311; the commands that stay and get a fix are the other parts.

## What Changes

- Delete `src/devops_cli/ai/spec/` (`__init__.py`, `verifier.py`), `src/devops_cli/ai/diagram.py`, `src/devops_cli/ai/chaos/` (`__init__.py`, `injector.py`, `models.py`) and `src/devops_cli/commands/ai_chaos.py`.
- Remove the CLI commands `devops config audit-stream` from `src/devops_cli/commands/config.py`, and `devops ai spec`, `devops ai diagram` and `devops ai chaos-model` from `src/devops_cli/commands/ai.py`, with the `ai_chaos` import of `commands/ai.py`.
- Remove `stream_audit_records` from `src/devops_cli/core/audit.py`. `record_audit_event` and `_resolve_audit_log_dest` stay: `record_audit_event` calls `_resolve_audit_log_dest` at `src/devops_cli/core/audit.py:40`.
- Remove `plan_ai_chaos_model` from `src/devops_cli/ai/ai_plans.py`.
- Remove the two rows `("ai", "chaos-model")` and `("ai", "diagram")` from `CONST_MCP_EXPOSURE_TABLE` (`src/devops_cli/config/constants.py:329`, `:332`). `generate_mcp_tools` (`src/devops_cli/ai/mcp/generator.py:846`) makes one MCP tool for each row, so the tools `ai_chaos_model` and `ai_diagram` leave the server. Remove the `ai_diagram` row of `PATH_CONFINEMENTS` (`src/devops_cli/ai/mcp/path_confinement.py:26`).
- Remove the MCP resources `resource://tf/cost/latest` and `resource://k8s/logs/recent` and their functions (`src/devops_cli/ai/mcp/server.py:312-327`).
- Remove the help entries that only the deleted commands used (`src/devops_cli/lang/en/help.py`): `chaos_mode`, `chaos_latency_ms` and `chaos_error_rate` of `HELP.options` (`:64-68`); `verify_spec`, `spec_path`, `diagram`, `diagram_type` and `chaos_model` of `HELP.ai` (`:145-167`); and `HELP.config.destination` (`:2948`). `HELP.options.fallback_provider` and `HELP.options.fallback_model` stay for `devops ai failover` (`src/devops_cli/commands/ai_controller.py:92`, `:96`).
- Remove the `devops ai chaos-model` example from the knowledge base page `src/devops_cli/ai/knowledge_base/it_domains/topics/model_governance_routing_and_curation.md:146`.
- Delete the tests of the deleted code (`tests/ai/spec/test_ai_spec.py`, `tests/ai/test_ai_diagram.py`, `tests/telemetry/test_ai_chaos_model.py`) and the deleted parts of the tests that stay (`tests/core/test_audit_stream.py`, `tests/core/test_audit_logger.py`, `tests/commands/test_config_cmd.py`, `tests/commands/test_config_commands.py`, `tests/commands/test_config_workspace_docs_dry_run.py`, `tests/commands/test_ai_local_dry_run.py`, `tests/commands/test_ai_model_gateway_dry_run.py`, `tests/commands/test_cli_format_adoption.py`, `tests/ai/mcp/test_mcp_tool_registry.py`), delete the rows of the three deleted test modules from `tests/module_durations.json`, and update the MCP tool listing snapshot `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`.
- Regenerate the generated documents (`docs/CLI_REFERENCE.md`, `docs/MCP_TOOLS.md`, `docs/commands/ai.md`, `docs/commands/config.md`) with `uv run devops docs generate`.
- Correct the three specs that name a deleted item: `command-dry-run-class` (three requirements hold fewer commands), `lint-nesting-cap` (the requirement of the `devops ai spec` verifier is removed, and the Purpose sentence that names `devops ai spec` is corrected in the spec file, because archive ignores a delta Purpose for an existing spec), `docs-site` (the requirement "Diagram generator emits flowchart" is removed).
- A consumer observes the change: four commands and two MCP resources are gone, and two MCP tools are gone. The change therefore carries spec deltas.
- The census of the deleted names in `src`, `tests`, `docs` and `openspec/specs` is 93 lines in 32 files (`git grep -n -E 'audit-stream|stream_audit_records|devops_cli\.ai\.(spec|diagram|chaos)|ai_diagram|ai_chaos_model|resource://tf/cost/latest|resource://k8s/logs/recent|ai chaos-model|ai diagram|ai spec\b' -- src tests docs openspec/specs ':(exclude)docs/agent/archive'`). Each line is removed or regenerated by this change. The six lines in `openspec/specs` leave only at archive: five belong to requirements that the deltas of this change change or remove, and the sixth is the Purpose sentence that the change edits in the spec file. So the census over `openspec/specs` runs after the archive. Two places keep a deleted name, each with a reason: `CHANGELOG.md` (the release history of the project) and `docs/agent/archive/` (the archived phase notes).
- Retained: `record_audit_event`, `devops ai failover` and `devops k8s chaos`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None. The change removes behavior and adds no requirement.

### Modified Capabilities

- `command-dry-run-class`: the requirements `local-ai-tools-no-external-request`, `local-ai-controller-harness-no-external-request` and `config-no-external-request` list the commands of each dry-run class; each holds one deleted command fewer.
- `lint-nesting-cap`: the requirement `The architecture spec verifier has no indentation rule` describes the deleted command `devops ai spec` and is removed.
- `docs-site`: the requirement `Diagram generator emits flowchart` describes the deleted module `src/devops_cli/ai/diagram.py` and its test and is removed.
- `ai-checkout-root`: the requirement `The code maps read the checkout they run in` names the deleted command `devops ai diagram` no more.

## Impact

- Code: `src/devops_cli/commands/ai.py`, `src/devops_cli/commands/config.py`, `src/devops_cli/core/audit.py`, `src/devops_cli/ai/ai_plans.py`, `src/devops_cli/ai/mcp/server.py`, `src/devops_cli/ai/mcp/path_confinement.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/ai/knowledge_base/it_domains/topics/model_governance_routing_and_curation.md`. Deleted: `src/devops_cli/ai/spec/`, `src/devops_cli/ai/diagram.py`, `src/devops_cli/ai/chaos/`, `src/devops_cli/commands/ai_chaos.py`.
- Tests: the three test files of the deleted code, the deleted parts of nine test files that stay, the three rows of `tests/module_durations.json` and the MCP tool listing snapshot.
- Documents: the four generated pages under `docs/`, and the four specs above. One spec file, `openspec/specs/lint-nesting-cap/spec.md`, has its Purpose sentence corrected by hand.
- No new dependency, option, setting, manifest or message catalog entry.

## Feasibility

**Premise verdict:** holds

Each item of #11378 is present in the tree of `main` at `febd6954a`, and the probe of the issue ran here:

- `uv run --no-sync devops ai spec does-not-exist.md` printed `✓ Architecture specification verified: 1143 invariants satisfied.` with exit status 0. `src/devops_cli/ai/spec/verifier.py:86-100` loops over `src/**/*.py` and tests the fixed set `{"telnetlib", "cgi", "pipes"}`; `spec_path` is never opened.
- `git grep -n '"--mock"' -- src/devops_cli/ai/mcp/server.py` printed `src/devops_cli/ai/mcp/server.py:316` with `["uv", "run", "devops", "tf", "cost", "breakdown", ".", "--mock", "--json"]`, the body of `get_tf_cost_latest_resource` (`:312-318`).
- `src/devops_cli/core/audit.py:103-118`: `stream_audit_records` opens `_resolve_audit_log_dest(log_file)` and counts its lines; the argument `destination_url` appears nowhere else in the body. `src/devops_cli/commands/config.py:767-776` prints the count with the URL.
- `src/devops_cli/ai/diagram.py:46` and `:83` are the literals `"flowchart TD"` and `"flowchart LR"` inside fixed lists; only the subsystem names of `generate_architecture_diagram` (`:30-45`) come from the tree.
- `src/devops_cli/ai/chaos/injector.py`: `execute` (`:208`) calls `_execute_fallback_recovery` (`:80`), which calls `_invoke_model_fallback` (`:55`). `git grep -n "get_llm_client" -- src/devops_cli/ai/chaos` prints two lines, `:64` and `:72`, both inside `_invoke_model_fallback`, which builds its client from `config.fallback_provider` and `config.fallback_model`.
- `src/devops_cli/ai/mcp/server.py:321-327`: the argv of `resource://k8s/logs/recent` holds `"{}"` in the pod-name position.
- One tool exists for each row of `CONST_MCP_EXPOSURE_TABLE`: `src/devops_cli/ai/mcp/generator.py:846` loops over that table, and `tests/ai/mcp/test_mcp_tool_registry.py:22-37` asserts the tool names equal the table plus five hand-written tools. `tests/ai/mcp/test_mcp_exposure_table.py:65-73` fails when a row names no command of the tree, so the two rows go with the two commands.
- Neither deleted tool is named in a role table: `git grep -n "ai_diagram\|ai_chaos_model" -- src/devops_cli/roadmap` prints nothing, so the job role tool counts `(29, 16, 17)` of `tests/ai/mcp/test_mcp_http.py:101` do not change.

## Existing Tool Considered

The alternatives block of #11378 records `none`, with no tool and the reason there: the work deletes this repository's own commands, tools and resources, and builds no replacement. `openspec` (2.4.1), `syrupy` for the MCP tool listing snapshot and `uv run devops docs generate` for the generated pages already do the parts that need a tool. Written cost of building a replacement: not applicable, because the change adds no behavior. Internal code the change deletes: `devops_cli.ai.spec` (`verify_architecture_spec`), `devops_cli.ai.diagram` (`generate_architecture_diagram`, `generate_threat_diagram`), `devops_cli.ai.chaos` (`ModelChaosInjector`, `ChaosConfig`, `ChaosFaultResult`, `ModelChaosReport`), `devops_cli.commands.ai_chaos` (`run_chaos_model_cmd`), `stream_audit_records`, `plan_ai_chaos_model`, the two `CONST_MCP_EXPOSURE_TABLE` rows, the two MCP resources and the nine help entries named above.
