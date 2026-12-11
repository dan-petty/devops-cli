# Proposal: State how hold-release holds the release PR (#8343)

## Why

`RELEASE_CYCLE.md` stated that the `hold-release` label alone stops an automatic release. Starting at `dan-petty/github-workflows` v0.8.17 (pinned at v0.12.0 in `.copier-answers.yml`), the release workflow reads `hold-release` on each push to `main` and runs `gh pr merge --disable-auto` when the label is set, so holding an already-armed release immediately requires both adding `hold-release` and disabling auto-merge once.

## What Changes

- Update `RELEASE_CYCLE.md` to document the two-step hold procedure: add `hold-release` and click **Disable auto-merge** once, note that subsequent pushes to `main` keep auto-merge off while the label stays, and state that removing `hold-release` lets the next push re-arm auto-merge (or the owner merges manually).
- Delivered in the same pull request as #8548 (ADR 0058), which rewrites the same `RELEASE_CYCLE.md` paragraphs and refreshes `.github/labels.yml` from `copier update`.

## Existing Tool Considered

The reusable release workflow in `dan-petty/github-workflows` v0.8.17+ implements the label check. This change updates documentation only.

## Impact

- Affected docs: `RELEASE_CYCLE.md`, `.github/labels.yml`
