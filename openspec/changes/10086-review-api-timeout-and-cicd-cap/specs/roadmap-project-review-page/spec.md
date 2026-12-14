## ADDED Requirements

### Requirement: Narrative API errors degrade to data-only fallback
`generate_review_narrative()` SHALL catch `pydantic_ai.exceptions.ModelAPIError` (including `ModelTimeoutError`, `ModelConnectionError`, and `ModelHTTPError`) and `UserError`, emit the deterministic data-only fallback paragraphs, and increment `devops_cli_project_review_narrative_total{result="fallback"}` without aborting `run_review()`.

#### Scenario: ModelTimeoutError triggers data-only fallback
- **WHEN** the narrative model raises `ModelTimeoutError` during `generate_review_narrative()`
- **THEN** `generate_review_narrative()` returns `result="fallback"` with data-only paragraphs and increments `devops_cli_project_review_narrative_total{result="fallback"}`

### Requirement: CI/CD collector slices high-volume run ranges past the 10-page cap
When completed GitHub Actions runs across the baseline and review window exceed the 10-page (1,000-run) single-query limit, `collect_ci_cd()` SHALL fetch the review window in daily slices and the trailing baseline in evenly spaced slices with bounded per-slice pages, deduplicate runs by id, and record a sampling note in `CiCdReview.reason` whenever any slice is capped.

#### Scenario: High-volume repository populates CI/CD stats without hitting the page cap
- **WHEN** the initial combined `/actions/runs` query reports `total_count` above 1,000 or raises a page-cap `GitHubUnreadError`
- **THEN** `collect_ci_cd()` splits the window and baseline into bounded time slices, returns `status="ok"` with daily and baseline statistics, deduplicates overlapping run ids, and surfaces the sampling note in `source_note` when slices are capped
