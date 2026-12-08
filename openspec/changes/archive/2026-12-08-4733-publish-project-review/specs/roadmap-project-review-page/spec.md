# Delta Specification: roadmap-project-review-page

## ADDED Requirements

### Requirement: Publish a review window to the content store and GitHub tracker
`devops roadmap review publish <dir>` and `devops roadmap review run --publish` SHALL rebuild `review.html`, `summary.md`, and `charts/*.vl.json`, upload artifacts through `publish_file` (after preflight immutability checks and before updating per-repo `index.json`/`index.html`), and create or update one comment marked with `<!-- devops-project-review window=<id> -->` on the repository brain tracker issue within `CONST_GITHUB_COMMENT_MAX_CHARS`, keeping local files and commenting `report not published` on store outages.

#### Scenario: Publish, idempotent rerun, replace guard, private routing, and outage recovery
- **WHEN** Tests run `publish <dir>` across public, private, versioned, unchanged, changed (with and without `--replace`), long-summary, missing-tracker, `--dry-run`, missing `store.web_base_url`, and store-outage fixtures against `InMemoryStoreClient` and `GitHubApiFake`
- **THEN** Public windows write to `reports`, private windows to `reports-private` with `/private/` links, `VERSION` splits pages under `project-review/version/`, unchanged reruns write zero window objects, changed windows without `--replace` abort before writes, outages keep the folder and fail with a named error, and `--dry-run` makes zero requests
