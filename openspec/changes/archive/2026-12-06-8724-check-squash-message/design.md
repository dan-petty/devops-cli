# Design

## Decisions
- Run the check inside the existing repository-owned `semantic-title` job of `.github/workflows/pr-checks.yml` rather than the Copier-managed `pr-title.yml` or a new unrequired check.
- Pin `@conventional-commits/parser` to `0.4.1` in `package.json` and `package-lock.json` and install with `npm ci --ignore-scripts`.
- Pass `PR_TITLE`, `PR_NUMBER`, and `PR_BODY` to `.github/scripts/check-squash-message.mjs` via workflow `env` variables so `zizmor` injection rules hold.
- Parse only the text between `BEGIN_COMMIT_OVERRIDE` and `END_COMMIT_OVERRIDE` when present.

## Rejected alternatives
- Modifying `.github/workflows/pr-title.yml` (overwritten by Copier updates).
- Building a custom parser (would drift from `release-please`).
