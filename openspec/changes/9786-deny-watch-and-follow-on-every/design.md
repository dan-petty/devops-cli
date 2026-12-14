# Design

## Context

See proposal.md for motivation.

- `generate_mcp_tools` (`src/devops_cli/ai/mcp/generator.py:849-867`) builds one tool for each row of `CONST_MCP_EXPOSURE_TABLE`, and `_create_tool_function` (`generator.py:805-811`) gives each tool the parameters from `_introspect_command_parameters`.
- `_introspect_command_parameters` (`generator.py:578-620`) skips an option when the per-path `_PATH_PARAM_RESTRICTIONS` denies it or when its `allowed` set omits it (`generator.py:584-592`). `generator.py:584` is the only read of `_PATH_PARAM_RESTRICTIONS` in `src/`.
- The only deny of `watch` is `("k8s", "pods")` (`generator.py:287-288`). The `allowed` set of `("k8s", "security-stream")` names `follow` (`generator.py:401-415`), and so does the set of `("k8s", "logs")` (`generator.py:450-465`).
- A probe of `published_schemas()` on this checkout lists 154 tools, and 5 publish `watch` or `follow`. The issue names 4 of them; `argo_cd_applications_get` is the fifth.
- A published schema has `additionalProperties: false` (`tests/ai/mcp/test_mcp_tool_schemas.py:76-89`), and `ArgumentContractMiddleware` checks each call against the published schema before the handler runs (`src/devops_cli/ai/mcp/server.py:480`).
- Tests read the generated schema: `tests/ai/mcp/test_mcp_exposure_table.py:31-61` computes the expected parameters with the same restriction logic, `tests/ai/mcp/test_k8s_logql.py:541-552` lists the parameters of `k8s_logs`, and `tests/ai/mcp/test_mcp_roles.py:334-345` reads the options of the stdio server.

## Goals / Non-Goals

**Goals:**

- One rule denies `watch` and `follow` for every generated tool.
- The `("k8s", "pods")` deny entry and the `follow` entries of the two `allowed` sets are gone.
- A call that gives `watch` or `follow` fails with `HALLUCINATED_PARAM` before the dispatcher runs.

**Non-Goals:**

- Change a CLI command or its options. `devops k8s pods --watch`, `devops k8s logs --follow` and the other commands keep them.
- Add or remove a tool, change a timeout, or change the role transform list of `src/devops_cli/ai/mcp/remote.py`.
- Add a dependency or a FastMCP middleware.

## Decisions

### One module-level deny set in the parameter builder

Add `_GLOBALLY_DENIED_PARAM_NAMES: frozenset[str] = frozenset({"watch", "follow"})` beside `_IGNORED_PARAM_NAMES` (`generator.py:25`). In `_introspect_command_parameters`, skip a parameter when its name is in that set, before the per-path restriction. Remove the `("k8s", "pods")` entry and the comment above it. Remove `follow` from the `allowed` sets of `("k8s", "security-stream")` and `("k8s", "logs")`, and the comment that gives the follow budget of `security-stream`.

The guard sits in the one function that every generated tool calls, so the stdio server and each role server lose the options together. The argument contract then refuses a call that gives one, because the option is absent from the schema and the schema sets `additionalProperties: false` (`server.py:480`). The command keeps its option for a person.

### The exposure-table test applies the same rule

`tests/ai/mcp/test_mcp_exposure_table.py` builds its expected parameters from `_PATH_PARAM_RESTRICTIONS` alone. Import `_GLOBALLY_DENIED_PARAM_NAMES` and skip those names in the expected list, so the test checks the rule instead of contradicting it.

### Tests that name the removed options change with the rule

`tests/ai/mcp/test_k8s_logql.py` drops `follow` from `LOGS_TOOL_PARAMETERS`. `tests/ai/mcp/test_mcp_roles.py` keeps its assertion on `dry_run`, `json_fields`, `jq_expr`, `template` and `json_output`, drops `follow` from the stdio assertion, and asserts that `follow` is absent. `tests/commands/k8s/test_k8s.py` keeps the `--interval` refusal and drops only its `_PATH_PARAM_RESTRICTIONS` assertion and the import that it used. The listing snapshot is regenerated with `--snapshot-update`.

## Rejected alternatives

- **A FastMCP argument transform on each server.** `Tool.from_tool(..., transform_args=...)` belongs to one server (`src/devops_cli/ai/mcp/remote.py:158-178`), so the stdio server and each role server would each need the transform list, and the generator schema would keep the option. A new server would need the list again. The generator rule reaches all of them from one place.
- **Keep the per-command deny and add an entry for each command.** The single entry at `generator.py:288` shows the pattern: a new command that takes `watch` or `follow` publishes it until a person adds another entry. The 5 tools come from 4 rows of `CONST_MCP_EXPOSURE_TABLE` (`src/devops_cli/config/constants.py:353-354,406,408,437`), so this option adds 4 more entries and keeps the failure mode.
- **Deny only `watch`, as the issue title says.** A `follow` call of `k8s_logs` holds a client for up to its 300 s timeout (`constants.py:406`), and `k8s_security_stream` for up to 60 s (`constants.py:408`). The same failure remains.
- **Remove the tools from the exposure table.** The commands give data to a person and to a model without the long-running option. The issue asks to keep each tool and remove only the option.

## Risks / Trade-offs

- A `k8s_logs` call without `follow` reads the last `tail` lines at once. A model loses streaming, but the CLI keeps `--follow` and the tool keeps `tail`.
- A `k8s_security_stream` call without `follow` reads the last `tail` lines at once, so the bounded follow window is gone from the tool. The CLI keeps `--follow`, and `duration` keeps its 1 to 30 bound.
- A `review_path` call without `watch` reviews once. The CLI keeps `--watch`.
- The exposure-table test can fail for the wrong reason if it does not apply the new rule. The test change above removes that risk.
