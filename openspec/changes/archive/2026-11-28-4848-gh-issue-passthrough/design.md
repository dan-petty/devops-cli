# Design: #4848 gh issue view, list, status, create pass-through and triage counts

## Decisions

1. **Shared pass-through argv and execution helpers**
   - Add `issue_view_args`, `plan_issue_view`, `issue_list_args`, `plan_issue_list`, `issue_status_args`, `plan_issue_status`, `issue_create_args`, and `plan_issue_create` in `src/devops_cli/github/issues.py` mirroring `pr_plans.py` without invoking REST helpers.
   - Add a single helper in `src/devops_cli/commands/gh.py` that checks `run_gh(cmd, check=False)`, emits masked `stdout` and (on failure) masked `stderr` unchanged, and exits with `res.returncode`.

2. **Triage owns label counts and MCP triage replacement**
   - `devops gh issue triage` calls `audit_issues_triage` and `get_issues_summary` and prints both the taxonomy audit table and the open-issue counts by priority, type, and milestone.
   - `src/devops_cli/ai/mcp/server.py` registers `resource://gh/issue/triage` running `devops gh issue triage`.
   - `src/devops_cli/roadmap/tools.py` names `gh_issue_triage` instead of `gh_issue_status` for `_EVERY_JOB_ROLE`.

3. **MCP allowlist, limit cap, and path confinement**
   - In `src/devops_cli/ai/mcp/generator.py`, register explicit `_PATH_PARAM_RESTRICTIONS` allowlists for `("gh", "issue", "view")` and `("gh", "issue", "list")` excluding `--web`, and attach `"bounds": {"limit": {"ge": 1, "le": DEFAULT_GH_REST_PER_PAGE}}` so `ArgumentContractMiddleware` publishes `maximum: 100` and refuses `-L > 100` and `--web` without starting `gh`.
   - Register `"gh_issue_create": frozenset({"body_file"})` in `PATH_CONFINEMENTS`.
