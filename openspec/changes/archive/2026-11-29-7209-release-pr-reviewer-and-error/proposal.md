# Proposal: #7209

## Why
Two review items from PR #7195 remain open on `main` (item 1 moved to `dan-petty/homelab#316`):
1. `.github/workflows/release.yml` (`Request review on the release pull request`) reads `.user.login` and `.requested_reviewers` from the release-please `pr` output, which omits both fields, causing `author` to be empty and `has_reviewer` to always be `false`.
2. `_handle_new_pull` in `src/devops_cli/roadmap/steps/open.py` leaves `client.request_pull_reviewers` unguarded so a refused review request stops label writes and `stage.pr` / `implement.pr` marks.

## What Changes
- Update `Request review on the release pull request` in `.github/workflows/release.yml` to fetch `gh api "repos/$REPOSITORY/pulls/$number"` and read `.user.login` and `.requested_reviewers` from that response.
- Wrap `client.request_pull_reviewers` in `_handle_new_pull` (`src/devops_cli/roadmap/steps/open.py`) in `try/except (GitHubOperationError, GitHubUnauthenticatedError)` logging a warning and continuing to labels and marks.
- Add a fail-to-pass unit test in `tests/roadmap/steps/test_roadmap_step_open.py`.

## Capabilities

### Modified Capabilities
- `roadmap-stage/open`: Continue writing labels and pull request marks when `request_pull_reviewers` is refused.
- `release-publication`: Read the release pull request author and requested reviewers from the GitHub REST pull request object before requesting a review.

## Impact
`.github/workflows/release.yml`, `src/devops_cli/roadmap/steps/open.py`, and `tests/roadmap/steps/test_roadmap_step_open.py`.

## Feasibility
Confirmed against `.github/workflows/release.yml`, `src/devops_cli/roadmap/steps/open.py`, and `tests/roadmap/steps/test_roadmap_step_open.py`.

## Existing Tool Considered
Uses `gh api` (GitHub CLI) already invoked in `.github/workflows/release.yml`; `try/except` in `_handle_new_pull` adds 4 lines matching the adjacent `add_pull_labels` error handler (~200 tokens, <5 minutes).
