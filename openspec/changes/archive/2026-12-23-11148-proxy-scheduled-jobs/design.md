# Design

## Decisions
- Add one small `GhApiSession` helper in `src/devops_cli/github/gh_api_session.py` instead of duplicating `gh api` logic in two commands.
- Use `gh api --include` with `parse_gh_include_output` and `Link: rel="next"` in `paginate()` so `get_job_run_times` stops after the pages it needs instead of downloading all pages with `--paginate --slurp`.
- Reuse `classify_gh_failure` on non-zero `gh api` exits, map `HTTP 404` to `GitHubNotFoundError`, and keep stderr in `GitHubOperationError` so failures remain visible.
- Keep `src/devops_cli/http/egress.py` unchanged.
- Keep `GitHubRenovateArtifactsClient(session=...)` accepting `GitHubSession` so callers and tests that inject a session stay compatible.

## Rejected alternatives
- **Loosen `src/devops_cli/http/egress.py` for `127.0.0.2`.** Rejected because #11148 requires owner approval for any egress rule change.
- **Use `gh api --paginate --slurp`.** Rejected because workflow run listings hold thousands of runs while `get_job_run_times` stops after the first page that supplies `count` completed runs.
- **Move both workflows to self-hosted runners.** Rejected because `gh api` keeps both workflows working on hosted runners with no runner-capacity change.
