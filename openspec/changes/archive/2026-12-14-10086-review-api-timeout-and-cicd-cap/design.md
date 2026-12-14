# Design

## Decisions

1. **Catch `ModelAPIError` and `UserError` in `generate_review_narrative()`**: `pydantic_ai.exceptions.ModelAPIError` is the base class for `ModelTimeoutError`, `ModelConnectionError`, `ModelHTTPError`, `ModelRateLimitError`, and `ModelServerError`. Catching `ModelAPIError` and `UserError` matches every other `pydantic_ai` caller in `devops_cli` (`intake_jev.py`, `decision_step.py`, `structured.py`) and ensures `run_review()` degrades to data-only fallback prose instead of aborting.
2. **Fast path + bounded time-slicing in `collect_ci_cd()`**:
   - First request the full `hist_start..window.end` range so repositories with <= 1,000 completed runs across 35 days keep the exact single-query behavior and read count.
   - When page 1 reports `total_count > 1,000` (the 10-page cap) or `GitHubUnreadError` reports `max_pages` exceeded, switch to sliced collection:
     - Review window `(window.start, window.end]`: one slice per day (capped at 14 slices for longer custom ranges) so every UTC day in the window populates the daily trend charts.
     - Historical baseline `[hist_start, window.start]`: up to 7 evenly spaced slices across the trailing baseline so all baseline weeks contribute equally.
   - Within each slice, read all pages when `total_count` fits within the slice page budget; when a single slice still exceeds the budget, stop after `_SAMPLED_PAGES_PER_SLICE` (2 pages = 200 completed runs) before requesting the next page so `PagedSession.pages` never raises `listing_past_page_cap`, and record a sampling note in `CiCdReview.reason`.
   - Deduplicate collected runs by integer `id` across slices.
   - Keep total API requests bounded (~30 requests, ~30-45 s) even on repositories with >40,000 runs per month.
3. **Transparent sampling disclosure in `presentation.py`**: When `CiCdReview.status` is `OK` and `CiCdReview.reason` is non-empty, append `ci.reason` to `source_note` in `build_ci_cd_context()`.

## Rejected alternatives

- **Unbounded binary bisection of all 35 days**: Live probes on `dan-petty/devops-cli` showed 1,004 to 1,891 completed runs per day (~40,000 runs across 35 days) at ~2 s per 100-run page. Fetching every run would require ~400 API requests (~800 s), exceeding the 480 s workflow timeout.
- **Filtering only `branch=main` runs**: Would omit pull-request CI workflows (`CI Quality Gate`, `PR Checks`), hiding most CI/CD duration and failure signals.
