# Design

## Decisions
- Parse cross-repository GitHub URLs (`https://github.com/<owner>/<name>/{pull,issues,discussions}/<n>`) and qualified `owner/name#<n>` references inside `_text_issues(text, own, *, repo=...)` rather than changing `body_hash.issue_references` globally for all intake/comment callers.
- Thread `repo` through `_wait_state`, `_still_waiting`, `_select_round`, `_Selection`, and `refine_left_out`, with fallback extraction from `item.url` so `explain` and standalone callers without an explicit `repo` argument behave identically.

## Rejected alternatives
- **Filter `#<n>` by probing GitHub and ignoring missing issues**: Causes extra API reads and masks genuine typos on own-repo issue numbers.
- **Ignore bare `#<n>` whenever preceded by `PR`**: Misses same-repo pull request references like `PR #12` without a cross-repository link.
