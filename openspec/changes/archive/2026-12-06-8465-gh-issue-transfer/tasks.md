# Tasks

## 1. Fail-first tests

- [x] 1.1 Add failing tests for `issue_transfer_args`, `plan_issue_transfer`, `gh_request_resource(["issue", "transfer", ...])`, `"gh issue transfer"` passthrough registration, `--dry-run`, and live `cli` dispatch
  - Verification: `$ uv run pytest -n 0 -q tests/github/test_gh_issues_milestones_labels_runs_dry_run.py tests/core/test_passthrough.py tests/commands/test_gh_issues_close.py`

## 2. Implementation & Docs

- [x] 2.1 Implement `issue_transfer_args`, `plan_issue_transfer`, `issues_transfer_cmd`, help strings, `"gh issue transfer"` passthrough entry, and `("issue", "transfer")` in `CONST_GH_GRAPHQL_PORCELAIN_COMMANDS`; update `docs/ROADMAP_WORKFLOW.md` and regenerate `docs/commands/gh.md`
  - Verification: `$ uv run devops docs generate && uv run pytest -n 0 -q tests/github/test_gh_issues_milestones_labels_runs_dry_run.py tests/core/test_passthrough.py tests/commands/test_gh_issues_close.py tests/docs/test_docs.py`
