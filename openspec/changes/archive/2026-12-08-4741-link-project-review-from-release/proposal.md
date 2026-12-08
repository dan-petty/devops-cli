# Proposal: #4741

## Why

Each GitHub release needs a link to the weekly project review that covers its week. Placing the link as a release asset downloads as an attachment and writing to GitHub Pages needs a commit on `main`, so the link belongs in the GitHub release body without adding any PR or issue number tokens that `release_feed` parses.

## What Changes

- Add `src/devops_cli/roadmap/release_review.py` with `render_review_line`, `update_release_body`, and a CLI entry point reading `gh release view --json body,publishedAt` JSON from stdin and writing the updated body to stdout while failing non-zero if `PROJECT_REVIEW_URL` is empty.
- Add `review-link` (`Link Project Review`) job to `.github/workflows/publish.yml` running after `assets` when `!cancelled() && needs.assets.result == 'success' && vars.PROJECT_REVIEW_URL != ''`.
- Update `RELEASE_CYCLE.md` (`When a Publish Job Fails`) to document that a failed `review-link` job leaves the release published and can be re-run cleanly.

## Capabilities

- Weekly project review link generation and idempotent release body replacement.
- Post-publication workflow linking gated on `vars.PROJECT_REVIEW_URL`.

## Impact

- Releases get a single marked review link line once `PROJECT_REVIEW_URL` is set after `#4733` publishes the first weekly review.
- `release_feed` pull request and closing-issue parsing remain unchanged because the line contains neither pattern.

## Feasibility

Verified `.github/workflows/publish.yml` (`assets` job), `src/devops_cli/roadmap/release_feed.py` (`_PULL_LINK`, `_CLOSING`), `src/devops_cli/roadmap/project_review/window.py` (`isocalendar()`), and `RELEASE_CYCLE.md` (`When a Publish Job Fails`).

## Existing Tool Considered

Uses existing `release-please`, `gh` CLI (`gh release view`, `gh release edit`), and Python `datetime.isocalendar()`. No new external tool or package added. Cost estimate: ~3,000 tokens to build.
