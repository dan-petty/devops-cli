# Tasks

## 1. Deny watch and follow in the generator (behavior)

- [x] 1.1 Add a failing test to `tests/ai/mcp/test_mcp_tool_schemas.py` that calls `published_schemas()`, named `test_no_generated_tool_publishes_a_long_running_option`. The test asserts the map names `argo_cd_applications_list`, `argo_cd_applications_get`, `review_path`, `k8s_logs` and `k8s_security_stream`, asserts that no schema has a `watch` property or a `follow` property, asserts that the two argo schemas have no `interval`, `review_path` has no `debounce_ms` and `k8s_security_stream` has no `duration`, and asserts that `pr_monitor` keeps `interval` and `k8s_chaos` keeps `duration`.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_tool_schemas.py`
- [x] 1.2 Add a failing parametrized test to `tests/ai/mcp/test_mcp_argument_refusal.py` that calls `argo_cd_applications_list` with `{"watch": True}`, `k8s_logs` with `{"follow": True}` and `k8s_security_stream` with `{"duration": 5}` through `call_tool`, and asserts `is_error`, `HALLUCINATED_PARAM` in the reply, and `handler_runner.call_count == 0`.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_argument_refusal.py`
- [x] 1.3 Add `_GLOBALLY_DENIED_PARAM_NAMES: frozenset[str] = frozenset({"watch", "follow"})` beside `_IGNORED_PARAM_NAMES` in `src/devops_cli/ai/mcp/generator.py`, and skip those names in `_introspect_command_parameters`. Remove the `("k8s", "pods")` entry and its comment, `follow` from the `allowed` sets of `("k8s", "security-stream")` and `("k8s", "logs")`, and the comment that gives the follow budget of `security-stream`. Remove `duration` from the `allowed` set of `("k8s", "security-stream")` and remove its `bounds` entry. Add `{"denied": frozenset({"interval"})}` for `("argo", "cd", "applications", "list")` and `("argo", "cd", "applications", "get")`, and `{"denied": frozenset({"debounce_ms"})}` for `("review", "path")`. In the same task, remove the `("k8s_security_stream", {"duration": 31}, "duration", "OUT_OF_RANGE")` row from `tests/ai/mcp/test_mcp_argument_refusal.py`, because the bound is gone and the row would fail.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_tool_schemas.py tests/ai/mcp/test_mcp_argument_refusal.py`
- [x] 1.4 Update `tests/ai/mcp/test_mcp_exposure_table.py` to skip `_GLOBALLY_DENIED_PARAM_NAMES` in its expected parameter list, so the test checks the new rule.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_exposure_table.py`
- [x] 1.5 Update `tests/ai/mcp/test_k8s_logql.py` so `LOGS_TOOL_PARAMETERS` has no `follow`; update `test_the_stdio_server_keeps_the_options_that_a_role_endpoint_leaves_out` in `tests/ai/mcp/test_mcp_roles.py` so the stdio assertion keeps `dry_run`, `json_fields`, `jq_expr`, `template` and `json_output` and asserts that `follow` is absent; update `test_k8s_pods_rejects_removed_interval_option` in `tests/commands/k8s/test_k8s.py` so the `--interval` refusal stays and the `_PATH_PARAM_RESTRICTIONS` assertion, its import and the words "and its MCP deny entry" of its docstring are gone.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_k8s_logql.py tests/ai/mcp/test_mcp_roles.py tests/commands/k8s/test_k8s.py`
- [x] 1.6 Update `test_no_tool_text_names_a_flag_that_the_tool_does_not_publish` in `tests/ai/mcp/test_mcp_tool_registry.py`: import `_GLOBALLY_DENIED_PARAM_NAMES` from `devops_cli.ai.mcp.generator` and skip a flag whose parameter name is in that set. Add a line to its docstring that says why. A flag that the test skips is a flag that the schema leaves out on purpose.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_tool_registry.py`
- [x] 1.7 Regenerate the stdio tool listing snapshot with `uv run pytest tests/ai/mcp/test_mcp_tool_listing.py --snapshot-update`, review that the diff removes only the `watch` and `follow` properties, the `interval` property of the two argo tools, the `debounce_ms` property of `review_path`, the `duration` property of `k8s_security_stream` with its bounds block (minimum 1, maximum 30), and their descriptions, and keep the regenerated snapshot.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_tool_listing.py`

- [x] 1.8 Add a failing test to `tests/core/test_fail_to_pass.py` for a replayed test that calls `record_property` under `filterwarnings = error`, then add `-o junit_family=legacy` to `CONST_FAIL_TO_PASS_PYTEST_FLAGS` and update the docstring of `src/devops_cli/core/fail_to_pass.py`. The requirement "A test that records a JUnit property passes in the replay" of `ci-fail-to-pass` records the rule.
  Verification: `$ uv run pytest -n 0 tests/core/test_fail_to_pass.py`
- [x] 1.9 Add the tests that prove the bounds: `--duration` of `k8s security-stream` in `tests/k8s/test_k8s_security_stream.py` (31, 1 and 3600 pass; 0 and 3601 fail), and the skip of `watch` and `follow` in `tests/ai/mcp/test_mcp_exposure_table.py`.
  Verification: `$ uv run pytest -n 0 tests/k8s/test_k8s_security_stream.py tests/ai/mcp/test_mcp_exposure_table.py`

## 2. Regenerate the MCP tool catalogue (docs)

- [x] 2.1 Run `uv run devops docs generate` and review `docs/MCP_TOOLS.md`: the parameter tables of `argo_cd_applications_list`, `argo_cd_applications_get`, `review_path`, `k8s_logs` and `k8s_security_stream` no longer hold a `watch` or `follow` row, and no longer hold the `interval` row of the two argo tools, the `debounce_ms` row of `review_path` and the `duration` row of `k8s_security_stream`.
  Verification: `$ uv run devops docs check`

## 3. Repository checks (verification)

- [x] 3.1 Run the MCP and k8s test files together.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp tests/commands/k8s/test_k8s.py`
- [x] 3.2 Run `uv run devops openspec validate 9786-deny-watch-and-follow-on-every --strict`, which checks the new `k8s-security-stream` spec delta.
  Verification: `$ uv run devops openspec validate 9786-deny-watch-and-follow-on-every --strict`
- [x] 3.3 Run the lint target of the repository.
  Verification: `$ make lint`

## Workflow follow-up

- Pending an agent: run `uv run pytest -n 4 tests/ai/mcp/test_mcp_tool_schemas.py -k test_no_generated_tool_publishes_a_long_running_option` on `origin/main` after the merge and post the `1 passed` result in one comment on #9786.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
