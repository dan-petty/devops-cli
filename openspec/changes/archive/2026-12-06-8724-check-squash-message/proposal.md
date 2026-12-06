# Proposal: #8724

## Why
`release-please` parses each squash commit message (`PR_TITLE (#PR_NUMBER)\n\nPR_BODY`) with `@conventional-commits/parser`. If a pull request body line cannot be parsed, `release-please` skips the commit from the release changelog without failing CI before merge.

## What Changes
- Pin `@conventional-commits/parser` `0.4.1` in root `package.json` and `package-lock.json`.
- Add `.github/scripts/check-squash-message.mjs` to check the squash message (or the `BEGIN_COMMIT_OVERRIDE` ... `END_COMMIT_OVERRIDE` block when present) and print the parser error with `line:column` and offending line on failure.
- Add `.github/scripts/check-squash-message.test.mjs` covering valid bodies, unparseable body lines, and `BEGIN_COMMIT_OVERRIDE` blocks.
- Wire Node setup, `npm ci --ignore-scripts`, `node --test`, and the script check into the `semantic-title` job of `.github/workflows/pr-checks.yml`.

## Capabilities
- `pr-squash-message-check`: Validate pull request squash commit messages with `@conventional-commits/parser` before merge.

## Impact
`.github/workflows/pr-checks.yml`, `.github/scripts/check-squash-message.mjs`, `.github/scripts/check-squash-message.test.mjs`, `package.json`, `package-lock.json`.

## Feasibility
Verified against `@conventional-commits/parser@0.4.1` and `.github/workflows/pr-checks.yml`.

## Existing Tool Considered
Uses `@conventional-commits/parser` `0.4.1` (exact parser used by `release-please`); the wrapper script and Node test avoid maintaining a duplicate parser (~20k tokens saved).
