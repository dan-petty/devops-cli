# Design

## Decisions

- Store pinned `chart.js@4.6.3` UMD and `report.js` once per content store bucket under `assets/` via `report-assets` and `report-assets-private` content kinds, referenced with relative paths (`bucket_asset_base`), and stage them locally beside `review.html` during offline `rebuild`.
- Hydrate all Chart.js canvases from one JSON `<script type="application/json" id="review-charts-data">` block using computed CSS design token variables so charts synchronize automatically with system and explicit `data-theme` changes.
- Collect CI/CD completed workflow runs over the review window plus a trailing 4-window baseline (capped at 90-day Actions retention and 10 pages), and compute SRE and scalar metric deltas from up to 8 prior sibling `data.json` snapshots.
- Keep `listing.issues_work`, `listing.pulls_work`, `listing.work_by_label`, and `github.release_list` on existing shared `listing` and `repos/{repo}/releases` reads so they add zero GitHub API calls.
- Group skipped, expired, and errored facts by `(status, reason)` inside collapsible coverage disclosures instead of repeating unavailable rows across empty section tables.

## Rejected alternatives

- Loading Chart.js from a public CDN: rejected because reports must hold zero external URLs and work inside private cluster buckets and offline rebuilds.
- Duplicating the Chart.js bundle into every window directory: rejected in favor of one SHA-256-deduplicated bucket-level `assets/` directory.
