# Tasks

## 1. Role endpoint tools

Kind: behavior.

- [x] 1.1 Write the failing tests: no role tool publishes one of the 9 left-out options, the planning role holds no tool that the pod cannot serve, `k8s_logs` has no LogQL option and refuses a call with no pod name or with a LogQL selector, each role tool with `repo` requires an owner/name, a call with no `repo`, a bad `repo` or `dry_run` is refused before a command runs, a valid call runs the command of the stdio tool, each description is the registry purpose, the planning list costs at most two thirds of the stdio form of its 30 tools, and the stdio server keeps its options.
  - Verification: `$ uv run pytest -q -n 4 tests/ai/mcp/test_mcp_roles.py`
- [x] 1.2 Add `role_tool` with FastMCP tool transformation, publish each job role tool through it, remove the 5 registry entries, correct 3 purposes, add `HELP.mcp.role_repo` and `HELP.mcp.role_pod`, make `REPO_MAX_LENGTH` the one bound of `repo`, and set the role counts to 25, 16 and 17.
  - Verification: `$ uv run pytest -q -n 4 tests/ai/mcp/test_mcp_roles.py tests/ai/mcp/test_mcp_http.py tests/roadmap/test_roadmap_tools.py`

## 2. Documents

Kind: documents.

- [x] 2.1 State in SECURITY.md (MCP Server on the Network) what a role endpoint publishes, and that `k8s_logs` has no LogQL mode there. Scope the `k8s-logs` requirement of the tool schema to the stdio server.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release of this change is live, list the tools of `/planning/mcp` with an MCP client in a pod that the policies admit, and run `devops k8s mcp-server-check`; the review agent posts the result on #9767 in one comment. Limit: the list holds 25 tools, no tool publishes `dry_run`, each tool that publishes `repo` requires it, `k8s_logs` requires `pod`, and the check exits 0.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
