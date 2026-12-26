# Design

## Context

See proposal.md — Why. The six items are deleted, not repaired. The commands that stay keep their behavior, and #11311 holds the other parts of the round.

## Goals / Non-Goals

- Goal: no CLI command, MCP tool, MCP resource, module or exported function of the six false-output items remains.
- Goal: the generated documents and the three specs that name a deleted item read correctly after the deletion.
- Non-goal: a replacement for `devops ai diagram`, `devops ai spec`, `devops ai chaos-model`, `devops config audit-stream` or the two MCP resources. No requirement of the change adds behavior.
- Non-goal: a new guard test. The cause is deleted, and no outside constraint blocks the deletion (AGENTS.md rule 11). The census command of the tasks proves that the names are gone.

## Decisions

### 1. Remove the MCP tools through `CONST_MCP_EXPOSURE_TABLE`, not through the role tables

`ai_chaos_model` and `ai_diagram` have no hand-written definition in `src/devops_cli/ai/mcp/server.py`. `generate_mcp_tools` makes one tool for each row of `CONST_MCP_EXPOSURE_TABLE` (`src/devops_cli/ai/mcp/generator.py:846`), and `tests/ai/mcp/test_mcp_tool_registry.py:22-37` asserts that the tool names equal the rows of that table plus five hand-written tools. So the deletion is the two rows `("ai", "chaos-model")` and `("ai", "diagram")` at `src/devops_cli/config/constants.py:329` and `:332`, and the `"ai_diagram"` row of `PATH_CONFINEMENTS` at `src/devops_cli/ai/mcp/path_confinement.py:26`.

Neither tool is named in a role table of `src/devops_cli/roadmap/tools.py` (`git grep -n "ai_diagram\|ai_chaos_model" -- src/devops_cli/roadmap` prints nothing), so the role tool sets of `src/devops_cli/ai/mcp/roles.py` and the counts `(29, 16, 17)` of `tests/ai/mcp/test_mcp_http.py:101` do not move.

The tool listing snapshot `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json` then differs in two keys. It is updated with the command that its own docstring names (`tests/ai/mcp/test_mcp_tool_listing.py:13-15`): `uv run pytest tests/ai/mcp/test_mcp_tool_listing.py --snapshot-update`, and the diff is read to check that only `ai_chaos_model` and `ai_diagram` leave.

**Rejected**: hiding the two tools from every role through `roles.py`. It leaves both tools in the `ops` catalogue and leaves `CONST_MCP_EXPOSURE_TABLE` naming two commands that no longer exist, which `tests/ai/mcp/test_mcp_exposure_table.py:65-73` refuses. **Rejected**: keeping the two commands and fixing them. That is a different item of #11311, and the refine round chose deletion for these six.

### 2. Delete `stream_audit_records` and keep the rest of `core/audit.py`

`record_audit_event` resolves its destination through `_resolve_audit_log_dest` (`src/devops_cli/core/audit.py:40`), and `tests/core/test_audit_stream.py:30-43` covers the security check of that function. So the deletion is the function `stream_audit_records` (`:103-118`) and the tests that call it (`tests/core/test_audit_stream.py:13-27`, `:45-72`; `tests/core/test_audit_logger.py:60-71`). The `_resolve_audit_log_dest` cases stay, and the `_resolve_audit_log_dest` half of `tests/core/test_audit_stream.py:45-72` stays with them.

**Rejected**: deleting `src/devops_cli/core/audit.py`. `record_audit_event` is retained by the issue, and other commands call it.

### 3. Delete the help entries that only the deleted commands used

`HELP.ai.spec_path` is used only at `src/devops_cli/commands/ai.py:1494`, `HELP.ai.diagram_type` only at `:1934`, `HELP.ai.chaos_model` only at `:2226` and `HELP.config.destination` only at `src/devops_cli/commands/config.py:770`. `HELP.options.chaos_mode`, `chaos_latency_ms` and `chaos_error_rate` are used only at `src/devops_cli/commands/ai_chaos.py:66`, `:70` and `:74`; `HELP.ai.verify_spec` and `HELP.ai.diagram` are already used nowhere in `src/` or `tests/` (`git grep -n -E 'HELP\.ai\.(verify_spec|diagram)' -- src tests` prints nothing) and describe only the deleted commands, so they go too. `HELP.options.fallback_provider` and `HELP.options.fallback_model` stay, because `devops ai failover` uses them at `src/devops_cli/commands/ai_controller.py:92` and `:96`; so do `HELP.ai.failover` and the `HELP.k8s.chaos_*` entries.

**Rejected**: leaving the entries. `AGENTS.md` forbids zombie code, and a help string of a command that no longer exists is dead text.

### 4. Correct the Purpose of `lint-nesting-cap` in the spec file

The Purpose of `openspec/specs/lint-nesting-cap/spec.md` says "with no nesting figure in `devops scan complexity` or `devops ai spec`". A delta `## Purpose` seeds only a spec that does not exist yet: the archive reports `delta Purpose ignored; <spec> already has one. Edit <target> directly to change it.` (`dist/core/specs-apply.js:261-270` of `@fission-ai/openspec` 2.4.1). So the change carries a REMOVED requirement delta and edits the Purpose sentence of `openspec/specs/lint-nesting-cap/spec.md` directly to "and with no nesting figure in `devops scan complexity`." The other two specs keep their Purpose text, which names no deleted item.

The census over `openspec/specs` therefore runs after the archive and not in the task group: the five matches in the removed and changed requirements leave the specs when the archive applies the deltas, and a hand edit of a target requirement would make its delta invalid.

**Rejected**: a delta `## Purpose`. Archive ignores it and prints a warning, so the stale name would stay in the spec tree and fail the census. **Rejected**: the census over `openspec/specs` before the archive. The target specs still name the deleted items until the archive applies the deltas, so the command exits 1 there; a hand edit of those requirements would make the REMOVED and MODIFIED deltas invalid.

### 5. Keep the two places that still hold a deleted name

- `CHANGELOG.md` holds the history of the releases.
- `docs/agent/archive/` holds the phase notes of work already done.

#11378 exempts these two places only. Its census must find no deleted name in `tests`, so task 2.4 also deletes the rows `"tests/ai/spec/test_ai_spec.py"`, `"tests/ai/test_ai_diagram.py"` and `"tests/telemetry/test_ai_chaos_model.py"` of `tests/module_durations.json`. The `test-durations` workflow writes that file from the JUnit reports of the shards (`.github/workflows/test-durations.yml:107`, `:116`), and a deleted test module has no report, so its next run writes no row for these three modules and the hand edit does not come back.

**Rejected**: leaving the three rows in `tests/module_durations.json` for the workflow to drop. That keeps a deleted name in `tests`, and #11378 fails its census there.

### 6. Count test registries that list the deleted commands

- `tests/commands/test_cli_format_adoption.py` lists `"ai chaos-model"`, `"ai diagram"` and `"ai spec"` (`:18`, `:26`, `:61`) in `CONST_CLI_VALUE_COMMANDS`, and `:113` asserts `len(CONST_CLI_VALUE_COMMANDS) == 125`. The three names go and the count becomes 122.
- `tests/commands/test_ai_local_dry_run.py:62`, `:80`, `:137`, `:143` and its imports of `diagram_cmd` and `spec_verify_cmd` go with the two commands.
- `tests/commands/test_ai_model_gateway_dry_run.py:27`, `:50`, `:171-174` go with `ai_chaos_model`, and `tests/commands/test_config_workspace_docs_dry_run.py:17`, `:74`, `:82` go with `audit_stream`.
- `tests/commands/test_config_cmd.py:300-334` and `tests/commands/test_config_commands.py:446-462` keep their `auth-headless` cases and drop the `audit-stream` cases.
- `tests/ai/mcp/test_mcp_tool_registry.py:156`, `:160` drop the two tool names from its literal list.

**Rejected**: keeping the deleted names as commented text. The census command would fail on the comment.

### 7. Regenerate the documents, do not edit them

`docs/CLI_REFERENCE.md`, `docs/commands/ai.md` and `docs/commands/config.md` end with "Generated by `uv run devops docs generate` ... Do not edit this file." (`docs/CLI_REFERENCE.md:3`), and `docs/MCP_TOOLS.md:3` names the same generator. One `uv run devops docs generate` rewrites all four, and `pre-commit run docs-check --all-files --hook-stage manual` fails while a generated page disagrees with the source.

The knowledge base page `src/devops_cli/ai/knowledge_base/it_domains/topics/model_governance_routing_and_curation.md` is not generated. Its line 146 is a `devops ai chaos-model --fallback-model qwen2.5-coder:14b --mode latency` example in a bash block; the line goes and the paragraph around it, which names no command, stays.

**Rejected**: a hand edit of the generated pages. The next `devops docs generate` would revert it.

## Risks / Trade-offs

- [A test outside the census files asserts a tool count or a command count] → the tasks run the whole `tests/ai/mcp` folder and the listed `tests/commands` files after the deletion, and the diff of the snapshot is read.
- [The `lint-nesting-cap` spec Purpose is edited by hand and a later archive rewrites it] → archive writes the Purpose of the existing file unchanged when no delta carries one, so the corrected sentence stays.
- [A hand edit of `tests/module_durations.json` conflicts with the weekly `test-durations` pull request] → the conflict is in the three deleted rows only, and a person resolves it when that pull request merges.

## Open Questions

None. Every decision above has a proof in the tree or in the output of a command.
