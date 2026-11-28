# Design

## Decisions
- **Shared comment builder and runner**: Put `pr_comment_args`, `plan_pr_comment`, `issue_comment_args`, and `plan_issue_comment` in `src/devops_cli/github/pr_plans.py` (or a shared helper called by both commands) so CLI execution and dry-run plans share the exact `gh` argv construction (`gh <group> comment <number> --body ...|--body-file ... [--repo <repo>]`).
- **Pass-through `--body-file` as `str | None`**: Keep `--body-file` as a plain string path rather than `typer.FileText` so `gh` itself reads the file or `-` and `--dry-run` touches no filesystem path and never blocks on stdin.
- **Fail closed on missing or conflicting body flags**: Validate before entering the dry-run branch so neither `--body` nor `--body-file` missing/conflicting reaches `gh`, exiting 2 with a message naming both flags.
- **Single-attempt write execution**: Pass `max_retries=0` to `run_gh` so transient errors or `secondary rate limit` responses never replay a `POST` that GitHub may have already accepted. Print `res.stdout` on success and exit with `res.returncode` (printing non-empty `res.stderr` if any) on failure.
- **Text-only MCP exposure in `ops`**: Add `("pr", "comment")` and `("gh", "issue", "comment")` to `CONST_MCP_EXPOSURE_TABLE` with `read_only=False` and `format_json=False`, and restrict parameters in `_PATH_PARAM_RESTRICTIONS` to `{"allowed": frozenset({"number", "body", "repo", "dry_run"}), "required": frozenset({"body"})}` so `body_file` maps to `HALLUCINATED_PARAM` and job roles exclude both tools.
- **Retire interim usage hints**: Remove the `pr comment` and `gh pr comment` fallback entries from `src/devops_cli/core/usage_hints.yaml` because those command paths now resolve directly.

## Rejected alternatives
- **Direct GitHub REST POST**: Rejected because `gh` already implements body-file reading, `-R` repo resolution, and comment URL output.
- **Reading `--body-file` via `typer.FileText`**: Rejected because `typer.FileText` opens files and stdin before `--dry-run` inspection.
- **Separate handler for `devops gh pr comment`**: Rejected because `gh.py` mounts `pr_app` at `gh pr`.
- **Publishing `body_file` in MCP tools**: Rejected because remote MCP callers must only pass inline text (`body`).
