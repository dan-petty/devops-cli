# comment-commands Specification

## Purpose

Wraps `gh pr comment` and `gh issue comment` behind paced single-attempt `run_gh` execution, `described=True` request plans, and text-only `ops` MCP tools.

## Requirements

### Requirement: PR and issue comment CLI commands and flags
The CLI SHALL provide `devops pr comment`, `devops gh pr comment` (via the `pr` mount), and `devops gh issue comment`, each accepting required positive integer `number`, `--body`/`-b`, `--body-file`/`-F` (`str | None`), `--repo`/`-R`, and `--dry-run`, with `@dry_run_class("request-plan")`.

#### Scenario: Missing or conflicting body flags exit 2
- **WHEN** a caller invokes any of the three comment commands with both `--body` and `--body-file` or with neither flag
- **THEN** the command exits with code 2, names `--body` and `--body-file` in the error, and invokes `gh` zero times

### Requirement: Dry run and non-retried gh comment execution
When `--dry-run` is passed, each command SHALL leave `--body-file` unread on disk and render one `POST repos/<owner>/<repo>/issues/<number>/comments` request with `described=True` containing the full `gh pr comment` or `gh issue comment` command without running `gh`. Otherwise, the command SHALL run `gh` once via `run_gh(..., max_retries=0)` and print `gh`'s returned URL to stdout, never retrying on `secondary rate limit`.

#### Scenario: Dry run with missing body file succeeds without running gh
- **WHEN** `devops pr comment 1 --body-file missing.md -R octo/repo --dry-run` runs
- **THEN** the command exits 0 and prints `POST repos/octo/repo/issues/1/comments` and `gh pr comment 1 --body-file missing.md --repo octo/repo` with zero `gh` invocations

### Requirement: Text-only write-role MCP tools and retired interim hints
`CONST_MCP_EXPOSURE_TABLE` SHALL include `("pr", "comment")` and `("gh", "issue", "comment")` with `read_only=False`. `_PATH_PARAM_RESTRICTIONS` SHALL expose `number` (`ge=1`), required `body`, `repo`, and `dry_run` only (rejecting `body_file` as `HALLUCINATED_PARAM`), `tools_for_role` SHALL include both only in `ops` and never in job roles, and interim `comment` rows in `src/devops_cli/core/usage_hints.yaml` SHALL be retired.

#### Scenario: Job roles exclude comment tools and MCP rejects body_file
- **WHEN** a test queries `tools_for_role` for job roles or dispatches `pr_comment` / `gh_issue_comment` with `body_file`
- **THEN** job roles exclude both tools and dispatching `body_file` returns `HALLUCINATED_PARAM` without running a command
