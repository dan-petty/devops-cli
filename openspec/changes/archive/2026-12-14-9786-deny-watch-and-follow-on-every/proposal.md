# Proposal

## Why

A generated MCP tool that publishes `watch` or `follow` holds its call open until the tool timeout and then fails, because the command runs until a person stops it (#9786). The generator denies `watch` for `k8s pods` only (the `("k8s", "pods")` entry of `_PATH_PARAM_RESTRICTIONS` in `src/devops_cli/ai/mcp/generator.py`), so five tools of the stdio server still publish one of the two options, and a workstation client such as Claude Code shows them.

## What Changes

- The generator denies `watch` and `follow` for every generated tool through one rule, in place of the `("k8s", "pods")` entry. The `allowed` sets of `k8s logs` and `k8s security-stream` lose `follow`.
- The options that act only with `watch` or `follow` leave the schema in the same change, because they do nothing once the denied option is gone: `interval` of `argo_cd_applications_list` and `argo_cd_applications_get`, `debounce_ms` of `review_path`, and `duration` of `k8s_security_stream` with its 1 to 30 bound. Per-path `denied` entries and one `allowed` set carry them. `interval` of other tools, such as `pr_monitor`, and `duration` of `k8s_chaos` stay, because they do not depend on `watch` or `follow`.
- Every generated tool omits both options from its published input schema. This covers the stdio server and each role server, which read the same generated tools. A call that gives one of the options is refused as `HALLUCINATED_PARAM` before the MCP dispatcher starts a command.
- The published schema of a tool is observable to an MCP client, so the change carries a spec delta: one new capability for the options of a generated tool, and three modified capabilities whose requirements name `follow` or `duration` on the stdio server.
- The Fail-to-Pass replay of this change errors at setup on `record_property` in `tests/ai/mcp/test_mcp_tool_schemas.py`: the default `xunit2` JUnit family holds no property, pytest warns, and the suite turns a warning into an error. The replay adds `-o junit_family=legacy` to `CONST_FAIL_TO_PASS_PYTEST_FLAGS`, which keeps the `classname` and `name` of a case. This came from the Fail-to-Pass repair round of this pull request, and the change keeps it here because the check cannot pass for this change without it. A new requirement of `ci-fail-to-pass` records it.
- Tests prove that no tool of the stdio server publishes `watch`, `follow` or one of the companion options, and that `argo_cd_applications_list`, `k8s_logs` and `k8s_security_stream` refuse a call that gives one before dispatch. The `--interval` removal test of `k8s pods` stays, and the stdio tool listing snapshot is regenerated.

The change fits one pull request.

## Capabilities

### New Capabilities

- `mcp-generated-tool-options`: which long-running options a generated MCP tool publishes, and the refusal of a call that gives one.

### Modified Capabilities

- `k8s-security-stream`: the requirement that the MCP tool bounds `duration` to 1 to 30 is removed, because the tool publishes no `duration`. The CLI bound 1 to 3600 moves to a new requirement.
- `k8s-logs`: the published parameters of the `k8s_logs` tool no longer hold `follow`.
- `ci-fail-to-pass`: a test that records a JUnit property passes in the replay (an added requirement).
- `mcp-role-endpoint-tools`: the stdio server no longer keeps `follow` and `watch`, so the requirement and its stdio scenario name them as the two options that the stdio server drops.

## Impact

- `src/devops_cli/ai/mcp/generator.py`: one module-level deny rule, the removed `("k8s", "pods")` entry, the two `allowed` sets that lose `follow`, the `duration` entry and its bound in the `allowed` set of `k8s security-stream`, and three per-path `denied` entries for the companion options.
- `openspec/specs/k8s-security-stream/spec.md`: the requirement for the 1 to 30 bound of the tool is removed by the delta.
- `tests/ai/mcp/test_mcp_tool_schemas.py`, `tests/ai/mcp/test_mcp_argument_refusal.py`: the new schema and refusal tests, and the removed `duration` bound row.
- `tests/ai/mcp/test_mcp_tool_registry.py`, `tests/ai/mcp/test_mcp_exposure_table.py`, `tests/ai/mcp/test_k8s_logql.py`, `tests/ai/mcp/test_mcp_roles.py`, `tests/commands/k8s/test_k8s.py`: the tests that name the removed options or the removed deny entry. The registry test skips the flags of the global deny rule.
- `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`: the regenerated listing.
- `src/devops_cli/config/constants.py`, `src/devops_cli/core/fail_to_pass.py`, `tests/core/test_fail_to_pass.py`, `openspec/specs/ci-fail-to-pass/spec.md`: the `junit_family=legacy` flag of the replay, its docstring, its test and its requirement.
- `docs/MCP_TOOLS.md`: regenerated, so the parameter tables of the five tools lose the removed rows.
- No command, CLI option, message, dependency, manifest or configuration change. The purpose text of a tool, which is the help text of its command, keeps its words about `--watch` and `--follow` (see design.md), and the registry test skips those two flags.

## Feasibility

The premise holds on this checkout, with two corrections.

- A probe of `published_schemas()` on this checkout lists 147 tools. Exactly five publish `watch` or `follow`: `argo_cd_applications_list` and `argo_cd_applications_get` (`watch`), `review_path` (`watch`), `k8s_logs` (`follow`) and `k8s_security_stream` (`follow`). The listing snapshot names the same five. The issue names only three of them (`argo_cd_applications_list`, `argo_cd_applications_get` and `k8s_logs`) and misses `review_path` and `k8s_security_stream`.
- `_introspect_command_parameters` in `src/devops_cli/ai/mcp/generator.py` is the one function that builds every generated tool's schema, and it is the only reader of `_PATH_PARAM_RESTRICTIONS`. The `("k8s", "pods")` entry is the only deny of `watch`.
- `devops argo rollouts status` is not an MCP tool. `CONST_MCP_EXPOSURE_TABLE` names only `("argo", "rollouts", "analyze")` under the rollouts group, so no `argo_rollouts_status` tool exists. The one rule still covers each tool that exists, and the plan adds no tool.
- `k8s_logs` has a 300 s timeout and `k8s_security_stream` a 60 s timeout in `CONST_MCP_EXPOSURE_TABLE`. A `follow` call of `k8s_logs` therefore holds a client for up to 300 s.

## Existing Tool Considered

FastMCP is in use. `Tool.from_tool(..., transform_args=...)` in `role_tool` of `src/devops_cli/ai/mcp/remote.py` hides an argument from one server's schema, and the role endpoint uses it for the nine left-out options (`_LEFT_OUT_OPTIONS`). It does not cover the need: a transform belongs to one server, so the stdio server and each role server would need their own list, and the generator schema that the servers read would keep the option. The rule here is a `frozenset` of two names and one guard in `_introspect_command_parameters`: about 40 tokens to build and keep, and minutes to fix. That is cheaper than a transform list on each server, and it removes the option at its source for every server.

Deleted internal code: the `("k8s", "pods")` deny entry, `follow` in the `allowed` set of `("k8s", "logs")`, `follow` in the `allowed` set of `("k8s", "security-stream")`, the comment that gives the follow budget of that tool, and its `duration` bound.
