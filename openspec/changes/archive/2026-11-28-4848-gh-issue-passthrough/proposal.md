# Proposal: #4848

## Why
Agents and callers type `gh` flags such as `--comments`, `--json`, `--jq`, `--template`, `--search`, `-L/--limit`, and `--body-file` on `devops gh issue view`, `list`, `status`, and `create`, and fall back to repeated REST `devops gh api` calls when the wrapper rejects them or only uses REST helpers. Meanwhile, `devops gh issue status` holds local label-count logic that belongs in `devops gh issue triage`.

## What Changes
- **Pass-through `gh issue` commands**:
  - `devops gh issue view` delegates directly to `gh issue view` forwarding `number`, `--comments/-c`, `--json`, `--jq/-q`, `--template/-t`, and `--repo/-R`, printing `gh`'s stdout, stderr, and exit code unchanged.
  - `devops gh issue list` delegates directly to `gh issue list` forwarding `--search/-S`, `--state`, `--milestone`, `--label`, `--json`, `--jq/-q`, `--template/-t`, `-L/--limit`, and `--repo/-R`, printing `gh`'s stdout, stderr, and exit code unchanged.
  - `devops gh issue status` delegates directly to `gh issue status` forwarding `--json`, `--jq/-q`, `--template/-t`, and `--repo/-R`, printing `gh`'s stdout, stderr, and exit code unchanged.
  - `devops gh issue create` delegates directly to `gh issue create`, adding `--body-file/-F`, and printing `gh`'s stdout, stderr, and exit code unchanged.
  - Remove calls to `get_repository_issue`, `get_repository_issues`, `issues_list_requests`, and `issues_status_requests` from `devops gh issue view`, `list`, and `status`, and declare `@dry_run_class("request-plan")` with `gh` argv request plans on each.
- **Triage owns label counts and MCP triage surface**:
  - Move open-issue label counts (by priority, type, and milestone) into `devops gh issue triage` alongside its taxonomy audit.
  - Rename the MCP resource `resource://gh/issue/status` to `resource://gh/issue/triage`, and replace `gh_issue_status` with `gh_issue_triage` in `src/devops_cli/roadmap/tools.py` for job roles.
- **MCP read allowlist and limit cap**:
  - Publish read flags only on `gh_issue_view` and `gh_issue_list` in MCP (`-w/--web` refused) and enforce `limit <= 100` (`DEFAULT_GH_REST_PER_PAGE`) on MCP `gh_issue_list`.
  - Confine `body_file` on `gh_issue_create` under the workspace tree.
- **Usage hints & docs**:
  - Remove retired `usage_hints.yaml` interim `gh api` hints for the newly supported `gh issue` flags and regenerate CLI/MCP reference documentation.

## Capabilities

### Modified Capabilities
- `gh-issues-view`: Replace REST single-issue rendering and PR refusal on `devops gh issue view` with direct `gh` pass-through for `view`, `list`, `status`, and `create --body-file`, move label counts to `triage`, update MCP triage tool/resource, and cap MCP `gh_issue_list` limit at 100.

## Impact
- **Code**: `src/devops_cli/commands/gh.py`, `src/devops_cli/github/issues.py`, `src/devops_cli/ai/mcp/generator.py`, `src/devops_cli/ai/mcp/path_confinement.py`, `src/devops_cli/ai/mcp/server.py`, `src/devops_cli/roadmap/tools.py`, `src/devops_cli/core/usage_hints.yaml`, `src/devops_cli/lang/en/help.py`
- **Docs**: Generated CLI and MCP reference docs, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/github_project_management.md`

## Feasibility
Verified against `src/devops_cli/commands/gh.py`, `src/devops_cli/github/issues.py`, `src/devops_cli/ai/mcp/generator.py`, `src/devops_cli/roadmap/tools.py`, and `gh issue {view,list,status,create} --help` in this workspace. `gh` already supports all forwarded options natively, and dependency `#4835` is closed.

## Existing Tool Considered
GitHub CLI (`cli/cli` `gh`, MIT, already in use across `devops gh` and `devops pr`). Using `gh` directly avoids reimplementing `--json` field validation, `--jq` libjq filtering, Go templates, search query assembly, and `--body-file` loading in Python.
