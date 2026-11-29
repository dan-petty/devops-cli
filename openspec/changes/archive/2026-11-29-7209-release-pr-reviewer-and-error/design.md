# Design

## Decisions
- Query `gh api "repos/$REPOSITORY/pulls/$number"` once in `.github/workflows/release.yml` to obtain both `.user.login` and `.requested_reviewers[].login` using the existing `GH_TOKEN`.
- Catch `(GitHubOperationError, GitHubUnauthenticatedError)` around `client.request_pull_reviewers` in `_handle_new_pull` (`src/devops_cli/roadmap/steps/open.py`), mirroring the adjacent `add_pull_labels` guard so label writes, marked comments, and PR marks still execute.

## Rejected alternatives
- Calling a separate `/requested_reviewers` endpoint plus a PR author call: doubles API calls for fields present on the single REST pull request payload.
- Leaving `request_pull_reviewers` unguarded: aborts label writes and marks whenever GitHub refuses a reviewer.
