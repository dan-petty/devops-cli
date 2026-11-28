# Proposal: #4855

## Why
No `devops` command posts a pull request or issue comment. CLI usage telemetry recorded 42 failed `devops pr comment` / `devops gh pr comment` calls and 1 failed `devops gh issues comment` call, forcing callers to fall back to raw `devops gh api -X POST` with inline shell bodies or `-F body=@<file>` arguments. Wrapping `gh pr comment` and `gh issue comment` removes the repeated lookup friction, keeps requests inside the paced `run_gh` session, and provides text-only MCP comment tools in the write role.

## What Changes
- Add `devops pr comment <number>` in `src/devops_cli/commands/pr.py` (automatically exposed at `devops gh pr comment` through the existing `pr` typer mount in `src/devops_cli/commands/gh.py`) and `devops gh issue comment <number>` in `src/devops_cli/commands/gh.py`.
- Accept `--body/-b`, `--body-file/-F` (`str | None` forwarded raw to `gh` without reading the file locally), `--repo/-R`, and `--dry-run`; exit 2 with `typer.BadParameter` naming `--body` and `--body-file` when both or neither are provided.
- Build request plans (`POST repos/<owner>/<repo>/issues/<number>/comments`) rendered with `described=True` under `@dry_run_class("request-plan")` with zero `gh` invocations on dry run.
- Execute real posts with `run_gh(..., check=False, max_retries=0)` so rate-limit refusals never trigger a duplicate POST, and write `gh`'s returned comment URL to stdout.
- Register `("pr", "comment")` and `("gh", "issue", "comment")` in `CONST_MCP_EXPOSURE_TABLE` (`read_only=False`), restrict MCP schemas via `_PATH_PARAM_RESTRICTIONS` to `number`, required `body`, `repo`, and `dry_run`, update `ROW_COUNT` in `tests/roadmap/stage/test_stage_run_allowlist.py`, remove interim `comment` hints from `src/devops_cli/core/usage_hints.yaml`, and regenerate CLI/MCP docs.

## Capabilities

### New Capabilities
- `comment-commands`: Wrap `gh pr comment` and `gh issue comment` via paced single-attempt `run_gh` calls, request-plan dry runs, and text-only `ops` MCP tools.

## Impact
- **Users & Agents**: Can post PR and issue comments with standard `gh` flags (`-b`, `-F`, `-R`, `--dry-run`) and without retries that risk double comments.
- **MCP**: Exposes `pr_comment` and `gh_issue_comment` solely in `ops` (and out of read-only job roles), refusing `body_file` at schema validation.
- **Dependencies**: Reuses existing `gh` CLI binary, `run_gh`, `PlannedRequest`, and FastMCP generator; adds no external packages.

## Feasibility
Confirmed against the codebase: `src/devops_cli/commands/gh.py` already mounts `pr_app` at `gh pr`, `src/devops_cli/github/rate_limiter.py` supports `max_retries=0` and classifies `comment` as a write verb, `src/devops_cli/ai/mcp/generator.py` enforces `_PATH_PARAM_RESTRICTIONS` with required fields, and `src/devops_cli/core/usage_hints.yaml` holds only two interim `comment` rows to retire.

## Existing Tool Considered
Reuses `cli/cli` (`gh`) (`gh pr comment` and `gh issue comment`) through `run_gh` rather than building REST POST, body-file reading, or URL formatting code.
