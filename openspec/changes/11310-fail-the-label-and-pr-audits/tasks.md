# Tasks

## 1. Behavior: the label audit fails when the pull-request read fails

Kind: behavior.

- [ ] 1.1 Add failing tests to `tests/commands/test_github_milestones.py` next to `test_cli_labels_audit` (`:97`). Import `_get_repo_prs` from `devops_cli.commands.gh` and keep `GitHubUnreadError` from `devops_cli.exceptions.git`.
  - `test_cli_labels_audit_fails_on_a_failed_pull_request_read`: answer `gh_edge` for `["gh", "pr", "list"]` with `ProcessAnswer(returncode=1, stderr=...)` whose stderr holds a token-shaped value as in `test_gh_issues_edit_error_masked` (`tests/commands/test_gh_cmd.py:573`). Assert `pytest.raises(GitHubUnreadError)` for `_get_repo_prs("o/r")`; run `runner.invoke(gh_app, ["label", "audit", "-R", "o/r"])` and assert exit 1, the masked form of the token in the output, no raw token value, no `comply with taxonomy` line, and a message that names the label audit.
  - `test_cli_labels_audit_fails_on_a_non_list_answer`, parametrized over `ProcessAnswer(stdout='{"message": "not a list"}')` and a non-JSON text answer: assert `_get_repo_prs` raises `GitHubUnreadError`, and the command exits 1 with `not a JSON list` in the output and no compliance line.
  - `test_cli_labels_audit_passes_on_an_empty_list`: answer `ProcessAnswer(stdout="[]")`, assert `_get_repo_prs` returns `[]`, and the command exits 0 with `All open pull requests comply with taxonomy labeling standards!`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_github_milestones.py` (the failure tests fail before task 1.2; the empty-list test passes before and after)
- [ ] 1.2 Change `_get_repo_prs` in `src/devops_cli/commands/gh.py:262-271` to raise `GitHubUnreadError` on an unreadable answer. Import `GitHubUnreadError` from `devops_cli.exceptions.git` and `cast` from `typing`. On a non-zero exit raise `GitHubUnreadError` with operation `gh_label_audit_pull_request_list`, message `GitHub gave no readable pull-request list for the label audit: <reason>`, and details `{"stderr": res.stderr}`, where the reason is `res.stderr.strip()` or `gh exited with status <returncode>`. On empty stdout, a `json.JSONDecodeError` or `ValueError`, or a decoded value that is not a list, raise `GitHubUnreadError` with the same operation and message and reason `the answer is not a JSON list`. Return `cast(list[dict[str, Any]], data)` only for a list. Update the docstring to say that an unreadable answer raises.
  Verification: `$ uv run pytest -n 4 tests/commands/test_github_milestones.py && uv run ruff check src/devops_cli/commands/gh.py && uv run mypy src/devops_cli/commands/gh.py`
- [ ] 1.3 Regenerate the command documents after the new error message under `src/devops_cli/commands/`. The help text does not change, so the run writes the same pages; commit each page that changes.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## 2. Behavior: the hardening report fails when the pull-request read fails

Kind: behavior.

- [ ] 2.1 Add failing tests to `tests/commands/test_pr_hardening_report.py` next to `test_hardening_report_list_no_defects` (`:200`). Import `_fetch_merged_prs_payload` from `devops_cli.commands.pr` and `GitHubUnreadError` from `devops_cli.exceptions.git`.
  - `test_hardening_report_fails_on_a_failed_pull_request_read`: answer the `gh` `pr` matcher with `ProcessAnswer(returncode=1, stderr=...)` whose stderr holds a token-shaped value as in `test_gh_issues_edit_error_masked` (`tests/commands/test_gh_cmd.py:573`). Assert `pytest.raises(GitHubUnreadError)` for `_fetch_merged_prs_payload(limit=100)`; run `cli(["pr", "hardening-report", "--fail-on-missing"])` and assert exit 1, the masked form of the token in the output, no raw token value, no `No merged defect pull requests found matching criteria.` line, and a message that names the hardening report.
  - `test_hardening_report_fails_on_a_non_list_answer`, parametrized over `ProcessAnswer(stdout='{"message": "not a list"}')` and a non-JSON text answer: assert `_fetch_merged_prs_payload` raises `GitHubUnreadError`, and the command exits 1 with `not a JSON list` in the output and no no-defect line.
  - `test_hardening_report_passes_on_an_empty_list`: answer `ProcessAnswer(stdout="[]")`, assert `_fetch_merged_prs_payload` returns `[]`, and both `cli(["pr", "hardening-report"])` and `cli(["pr", "hardening-report", "--fail-on-missing"])` exit 0 with `No merged defect pull requests found matching criteria.`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_pr_hardening_report.py` (the failure tests fail before task 2.2; the empty-list test passes before and after)
- [ ] 2.2 Change `_fetch_merged_prs_payload` in `src/devops_cli/commands/pr.py:2321-2331` to raise `GitHubUnreadError` on an unreadable answer. The module already imports `GitHubUnreadError` (`pr.py:39`). On a non-zero exit raise `GitHubUnreadError` with operation `gh_pr_hardening_report_pull_request_list`, message `GitHub gave no readable pull-request list for the hardening report: <reason>`, and details `{"stderr": res.stderr}`, where the reason is `res.stderr.strip()` or `gh exited with status <returncode>`. On empty stdout, a `json.JSONDecodeError` or `ValueError`, or a decoded value that is not a list, raise `GitHubUnreadError` with the same operation and message and reason `the answer is not a JSON list`. Return `cast(list[dict[str, Any]], data)` only for a list. Update the docstring to say that an unreadable answer raises.
  Verification: `$ uv run pytest -n 4 tests/commands/test_pr_hardening_report.py && uv run ruff check src/devops_cli/commands/pr.py && uv run mypy src/devops_cli/commands/pr.py`
- [ ] 2.3 Regenerate the command documents after the new error message under `src/devops_cli/commands/`. The help text does not change, so the run writes the same pages; commit each page that changes.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11310-fail-the-label-and-pr-audits`.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/commands/test_github_milestones.py tests/commands/test_pr_hardening_report.py` on `origin/main` and post one comment on #11310 with the result of both files and the count of passed tests.
- Pending a person: merge the pull request after the required checks pass.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
