# Design

## Context

See proposal.md for motivation.

- `generate_mcp_tools` in `src/devops_cli/ai/mcp/generator.py` builds one tool for each row of `CONST_MCP_EXPOSURE_TABLE`, and `_create_tool_function` gives each tool the parameters from `_introspect_command_parameters`.
- `_introspect_command_parameters` skips an option when the per-path `_PATH_PARAM_RESTRICTIONS` denies it or when its `allowed` set omits it. It is the only reader of `_PATH_PARAM_RESTRICTIONS` in `src/`.
- The only deny of `watch` is the `("k8s", "pods")` entry. The `allowed` sets of `("k8s", "security-stream")` and `("k8s", "logs")` name `follow`.
- A probe of `published_schemas()` on this checkout lists 152 tools, and 5 publish `watch` or `follow`. The issue names 3 of them (`argo_cd_applications_list`, `argo_cd_applications_get` and `k8s_logs`); `review_path` and `k8s_security_stream` are the two that it misses.
- A published schema has `additionalProperties: false` (test `test_every_published_schema_forbids_undeclared_parameters` in `tests/ai/mcp/test_mcp_tool_schemas.py`), and `ArgumentContractMiddleware` in `src/devops_cli/ai/mcp/server.py` checks each call against the published schema before the handler runs.
- Tests read the generated schema: `test_mcp_tool_schema_and_argv_parsing` in `tests/ai/mcp/test_mcp_exposure_table.py` computes the expected parameters with the same restriction logic, `LOGS_TOOL_PARAMETERS` in `tests/ai/mcp/test_k8s_logql.py` lists the parameters of `k8s_logs`, and `test_the_stdio_server_keeps_the_options_that_a_role_endpoint_leaves_out` in `tests/ai/mcp/test_mcp_roles.py` reads the options of the stdio server.

## Goals / Non-Goals

**Goals:**

- One rule denies `watch` and `follow` for every generated tool.
- The `("k8s", "pods")` deny entry and the `follow` entries of the two `allowed` sets are gone.
- The options that act only with `watch` or `follow` (`interval` of the two argo tools, `debounce_ms` of `review_path`, `duration` of `k8s_security_stream`) leave the schema with them.
- A call that gives `watch`, `follow` or one of those options fails with `HALLUCINATED_PARAM` before the dispatcher runs.

**Non-Goals:**

- Change a CLI command or its options. `devops k8s pods --watch`, `devops k8s logs --follow` and the other commands keep them.
- Add or remove a tool, change a timeout, or change the role transform list of `src/devops_cli/ai/mcp/remote.py`.
- Add a dependency or a FastMCP middleware.

## Decisions

### One module-level deny set in the parameter builder

Add `_GLOBALLY_DENIED_PARAM_NAMES: frozenset[str] = frozenset({"watch", "follow"})` beside `_IGNORED_PARAM_NAMES`. In `_introspect_command_parameters`, skip a parameter when its name is in that set, before the per-path restriction. Remove the `("k8s", "pods")` entry and the comment above it. Remove `follow` from the `allowed` sets of `("k8s", "security-stream")` and `("k8s", "logs")`, and the comment that gives the follow budget of `security-stream`.

The guard sits in the one function that every generated tool calls, so the stdio server and each role server lose the options together. The argument contract then refuses a call that gives one, because the option is absent from the schema and the schema sets `additionalProperties: false`. The command keeps its option for a person.

### The companion options leave with the denied options

Three options act only together with `watch` or `follow`. With the denied option gone, each stays in the schema and does nothing, so a model sees an option that it can set to no effect.

- `interval` of `argo_cd_applications_list` and `argo_cd_applications_get` is the polling interval of `--watch`. Add `("argo", "cd", "applications", "list")` and `("argo", "cd", "applications", "get")` to `_PATH_PARAM_RESTRICTIONS` with `{"denied": frozenset({"interval"})}`.
- `debounce_ms` of `review_path` is the debounce of the `--watch` file watcher. Add `("review", "path"): {"denied": frozenset({"debounce_ms"})}`.
- `duration` of `k8s_security_stream` is read only when `follow` is true (function `security_stream_argv` in `src/devops_cli/k8s/security_stream.py`). Remove `duration` from its `allowed` set and remove its `bounds` entry. Remove the argument-refusal row `("k8s_security_stream", {"duration": 31}, "duration", "OUT_OF_RANGE")` from `tests/ai/mcp/test_mcp_argument_refusal.py`; the other rows of that test keep covering `OUT_OF_RANGE`.

These are per-path entries and not names in the global set, because `interval` is a live option of `pr_monitor` and `duration` is a live option of `k8s_chaos`. The probe of `published_schemas()` shows only the three listed tools publish a companion option that depends on `watch` or `follow`.

### The purpose text of a tool keeps its words about the removed options

The purpose of a generated tool is the help text of its command. The text of `argo_cd_applications_get` and `argo_cd_applications_list` names `--watch`, and the `tail` parameter of `k8s_security_stream` says that it applies only without `--follow`. The CLI keeps both options and the text is correct for the command, so the plan does not change a docstring, which would change the help of the command for a person. A model that reads `--watch` cannot set it: a call that gives `watch` is refused with `HALLUCINATED_PARAM` and the reply names the valid parameters. The `duration` row and the `follow` row of the parameter tables in `docs/MCP_TOOLS.md` go away with the options.

The test `test_no_tool_text_names_a_flag_that_the_tool_does_not_publish` (`tests/ai/mcp/test_mcp_tool_registry.py`) fails on this text, because it reports each `--flag` in a tool text that the schema lacks. The fix is in the test and not in the help strings: the flags that `_GLOBALLY_DENIED_PARAM_NAMES` denies are left out of the schema on purpose, so the test skips a flag whose parameter name is in that set. The test keeps its check for every other flag. After the change, the test reports no item for `argo_cd_applications_list --watch`, `argo_cd_applications_get --watch` and `k8s_security_stream --follow`. No help string changes, so no CLI help spec changes.

### The exposure-table test applies the same rule

`tests/ai/mcp/test_mcp_exposure_table.py` builds its expected parameters from `_PATH_PARAM_RESTRICTIONS` alone. Import `_GLOBALLY_DENIED_PARAM_NAMES` and skip those names in the expected list, so the test checks the rule instead of contradicting it.

### Tests that name the removed options change with the rule

`tests/ai/mcp/test_k8s_logql.py` drops `follow` from `LOGS_TOOL_PARAMETERS`. `test_the_stdio_server_keeps_the_options_that_a_role_endpoint_leaves_out` in `tests/ai/mcp/test_mcp_roles.py` keeps its assertion on `dry_run`, `json_fields`, `jq_expr`, `template` and `json_output`, drops `follow` from the `_LOGQL_OPTIONS | {"follow"}` check, and asserts that `follow` is absent. `test_k8s_pods_rejects_removed_interval_option` in `tests/commands/k8s/test_k8s.py` keeps the `--interval` refusal and drops its `_PATH_PARAM_RESTRICTIONS` assertion, the import that it used and the words "and its MCP deny entry" of its docstring. The listing snapshot is regenerated with `--snapshot-update`.

## Rejected alternatives

- **A FastMCP argument transform on each server.** `Tool.from_tool(..., transform_args=...)` in `role_tool` of `src/devops_cli/ai/mcp/remote.py` belongs to one server, so the stdio server and each role server would each need the transform list, and the generator schema would keep the option. A new server would need the list again. The generator rule reaches all of them from one place.
- **Keep the per-command deny and add an entry for each command.** The single `("k8s", "pods")` entry shows the pattern: a new command that takes `watch` or `follow` publishes it until a person adds another entry. The 5 tools come from 5 rows of `CONST_MCP_EXPOSURE_TABLE` in `src/devops_cli/config/constants.py`, so this option adds 5 more entries and keeps the failure mode.
- **Deny only `watch`, as the issue title says.** A `follow` call of `k8s_logs` holds a client for up to its 300 s timeout in `CONST_MCP_EXPOSURE_TABLE`, and `k8s_security_stream` for up to 60 s. The same failure remains.
- **Remove the tools from the exposure table.** The commands give data to a person and to a model without the long-running option. The issue asks to keep each tool and remove only the option.

## Risks / Trade-offs

- A `k8s_logs` call without `follow` reads the last `tail` lines at once. A model loses streaming, but the CLI keeps `--follow` and the tool keeps `tail`.
- A `k8s_security_stream` call without `follow` reads the last `tail` lines at once, so the bounded follow window and its `duration` option are gone from the tool. The CLI keeps `--follow` and `--duration`.
- A `review_path` call without `watch` reviews once, and `debounce_ms` is gone with it. The CLI keeps `--watch` and `--debounce-ms`.
- An `argo_cd_applications_list` or `argo_cd_applications_get` call without `watch` reads once, and `interval` is gone with it. The CLI keeps `--watch` and `--interval`.
- The purpose text of a tool still names `--watch` or `--follow`, as the decision above says.
- The exposure-table test can fail for the wrong reason if it does not apply the new rule. The test change above removes that risk.
