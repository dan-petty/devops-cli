# Proposal: #5454

## Why
`devops pr describe` requires `<issue>` as a mandatory argument even when the active topic branch already holds it (`<type>/<issue>-<slug>`), emits no field labels when structured JSON is needed, does not explain the plain output line layout in command help, and rejects pull request numbers with a misleading "no item" message because GitHub's issues API returns pull requests alongside issues.

## What Changes
- Make `<issue>` optional in `devops pr describe`: when omitted, read the active branch and infer `<issue>` via `issue_of_branch`, printing `Issue: #<n> (from the branch name)` to stderr; when `<issue>` is provided, prefer it without printing the branch-name note; when no valid `<type>/<issue>-<slug>` branch matches, raise the native `Missing argument 'ISSUE'` error (exit 2).
- Add `--format` (`DescribeFormat`: `plain` default, `json`) to `devops pr describe`: `json` writes `{"title": ..., "body": ...}`, while `plain` keeps line 1 title, blank line 2, and body from line 3 unchanged.
- State `"Line 1 is the title. Line 2 is empty. The body starts on line 3."` in `HELP.pr.describe`.
- Reject pull request numbers in `describe_pull` by checking `store.pull_title(issue)` when `store.item(issue)` is `None`, exiting 1 with an error message naming the issue form.

## Capabilities
### Modified Capabilities
- `pull-request-form`: Extend `devops pr describe` with branch-based issue inference, explicit `--format plain|json`, documented plain output layout, and pull request number rejection.

## Impact
- `src/devops_cli/commands/pr.py` (`describe_pr`, `DescribeFormat`, `_resolve_describe_issue`)
- `src/devops_cli/roadmap/pull_describe.py` (`describe_pull`)
- `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`
- `docs/CLI_REFERENCE.md`, `docs/commands/pr.md`, `tests/commands/test_pr_describe.py`

## Feasibility
Verified on `origin/main`: `issue_of_branch` exists in `src/devops_cli/git/branch_form.py`, `_detect_current_branch` exists in `src/devops_cli/commands/pr.py`, `RoadmapStore.pull_title` exists in `store.py`/`github_store.py`/`roadmap_store.py`, and `StrEnum` choices satisfy `openspec/specs/cli-format-choices/spec.md`.

## Existing Tool Considered
Uses the existing `_detect_current_branch` git helper, `issue_of_branch` parser, and `emit_serialized` JSON output already present in the repository; no external tool covers project-specific `pr describe` behavior.
