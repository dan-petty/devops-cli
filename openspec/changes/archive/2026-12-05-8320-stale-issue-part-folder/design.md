# Design

## Decisions
- Restrict `_delivered_issues(added_paths)` in `src/devops_cli/docs/stale_issue.py` to match `_ARCHIVED_FOLDER` (`CONST_OPENSPEC_ARCHIVED_FOLDER_RE`) only, removing `_ACTIVE_FOLDER` matching and its unused import/regex constant.
- Keep `added_change_folder_paths` scoped to `git diff --name-only --diff-filter=AR` under `openspec/changes` so no GitHub API calls are added.

## Rejected alternatives
- **Check PR body `Closes #<n>` via GitHub API**: rejected because `check_stale_issue_cues` is purely local (filesystem + one local `git diff`) and adding a network call slows checks and violates test isolation.
- **Keep active folders in `_delivered_issues`**: rejected because active folders represent in-progress plans or part deliveries, not merged delivery of the referenced issue.
