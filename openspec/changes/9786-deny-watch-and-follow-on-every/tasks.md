# Tasks

## 1. Deny watch and follow in the generator (behavior)

- [ ] 1.1 Add a failing test to `tests/ai/mcp/test_mcp_tool_schemas.py` that calls `published_schemas()`, asserts the map names `argo_cd_applications_list`, `argo_cd_applications_get`, `review_path`, `k8s_logs` and `k8s_security_stream`, and asserts that no schema has a `watch` property or a `follow` property.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_tool_schemas.py`
- [ ] 1.2 Add failing tests to `tests/ai/mcp/test_mcp_argument_refusal.py` that call `argo_cd_applications_list` with `{"watch": True}` and `k8s_logs` with `{"follow": True}` through `call_tool`, and assert `is_error`, `HALLUCINATED_PARAM` in the reply, and `handler_runner.call_count == 0`.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_argument_refusal.py`
- [ ] 1.3 Add `_GLOBALLY_DENIED_PARAM_NAMES: frozenset[str] = frozenset({"watch", "follow"})` beside `_IGNORED_PARAM_NAMES` in `src/devops_cli/ai/mcp/generator.py`, and skip those names in `_introspect_command_parameters`. Remove the `("k8s", "pods")` entry and its comment, `follow` from the `allowed` sets of `("k8s", "security-stream")` and `("k8s", "logs")`, and the comment that gives the follow budget of `security-stream`.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_tool_schemas.py tests/ai/mcp/test_mcp_argument_refusal.py`
- [ ] 1.4 Update `tests/ai/mcp/test_mcp_exposure_table.py` to skip `_GLOBALLY_DENIED_PARAM_NAMES` in its expected parameter list, so the test checks the new rule.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_exposure_table.py`
- [ ] 1.5 Update `tests/ai/mcp/test_k8s_logql.py` so `LOGS_TOOL_PARAMETERS` has no `follow`; update `tests/ai/mcp/test_mcp_roles.py` so the stdio assertion keeps `dry_run`, `json_fields`, `jq_expr`, `template` and `json_output` and asserts that `follow` is absent; update `tests/commands/k8s/test_k8s.py` so the `--interval` refusal stays and the `_PATH_PARAM_RESTRICTIONS` assertion and its import are gone.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_k8s_logql.py tests/ai/mcp/test_mcp_roles.py tests/commands/k8s/test_k8s.py`
- [ ] 1.6 Regenerate the stdio tool listing snapshot with `uv run pytest tests/ai/mcp/test_mcp_tool_listing.py --snapshot-update`, review that the diff removes only the `watch` and `follow` properties and their descriptions, and keep the regenerated snapshot.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_tool_listing.py`

## 2. Regenerate the MCP tool catalogue (docs)

- [ ] 2.1 Run `uv run devops docs generate` and review `docs/MCP_TOOLS.md`: the parameter tables of `argo_cd_applications_list`, `argo_cd_applications_get`, `review_path`, `k8s_logs` and `k8s_security_stream` no longer hold a `watch` or `follow` row.
  Verification: `$ uv run devops docs check`

## 3. Repository checks (verification)

- [ ] 3.1 Run the MCP and k8s test files together.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp tests/commands/k8s/test_k8s.py`
- [ ] 3.2 Run the lint target of the repository.
  Verification: `$ make lint`

## Workflow follow-up

- Pending an agent: run `uv run pytest -n 4 tests/ai/mcp/test_mcp_tool_schemas.py -k long_running` on `origin/main` after the merge and post the `1 passed` result in one comment on #9786.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
