# Design

## Decisions
- Keep `pr-checks.yml` as the sole pull-request title validator because the `main` ruleset requires `Semantic PR title`, while `pr-title.yml` was an unrequired duplicate.
- Keep `service-image-test.yml` and `devcontainer-image.yml` callable via `workflow_dispatch` for manual verification while relying on `publish.yml` to build, smoke-test, and scan all shipped images on release.
- Read configured scopes from `.copier-answers.yml` in `tests/roadmap/implement/test_roadmap_implement_title_sync.py` so the scope-label sync invariant remains enforced without `.github/workflows/pr-title.yml`.

## Rejected alternatives
- Deleting `service-image-test.yml` and `devcontainer-image.yml` completely: rejected because manual dispatch remains useful for debugging image changes before release.
- Removing `image-rescan.yml` completely: rejected because weekly scans of `:latest` images still catch post-release CVEs at minimal cost.
