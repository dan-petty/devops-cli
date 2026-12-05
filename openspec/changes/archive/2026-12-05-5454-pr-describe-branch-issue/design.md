# Design

## Decisions
1. **Reuse `_detect_current_branch` + `issue_of_branch`**: Infer `<issue>` when `issue is None` via existing helpers instead of adding a duplicate git branch parser, raising `click.MissingParameter` when the branch does not match `<type>/<issue>-<slug>`.
2. **Scoped `DescribeFormat(StrEnum)` (`plain`, `json`)**: Keep plain output unchanged for shell callers passing stdout directly into `devops pr create --title` / `--body`, while emitting `{"title", "body"}` via `--format json` in compliance with `cli-format-choices`.
3. **Pull request rejection via `store.pull_title(issue)`**: Check `store.pull_title(issue)` when `store.item(issue)` returns `None`, avoiding extra GitHub requests on valid issue calls while distinguishing pull request numbers cleanly.

## Rejected alternatives
- **Adding field labels to plain output**: Rejected because callers copy plain stdout into `devops pr create --title` and `--body`.
- **Unconditional preflight `gh pr view` check**: Rejected because it adds an extra request on every happy-path invocation.
