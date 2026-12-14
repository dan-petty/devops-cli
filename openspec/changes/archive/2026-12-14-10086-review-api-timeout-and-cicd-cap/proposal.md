# Proposal: #10086

## Why

A live `devops roadmap review run` for `2026-W50` fails or drops CI/CD baseline data on high-volume repositories for two causes:

1. `generate_review_narrative()` catches `UnexpectedModelBehavior`, `ModelRetry`, `AIClientError`, `TimeoutError`, and `OSError`, but omits `pydantic_ai.exceptions.ModelAPIError` (including `ModelTimeoutError`, `ModelConnectionError`, and `ModelHTTPError`) and `UserError`. When the model endpoint times out, `devops roadmap review run` exits with `UNEXPECTED_ERROR: Request timed out.` instead of emitting the data-only fallback narrative.
2. `collect_ci_cd()` requests the full 35-day span (`28d` baseline + `7d` window) in one `/actions/runs` listing capped at 10 pages (1,000 runs). High-volume repositories exceed 10 pages across 35 days, trigger `GitHubUnreadError`, and render an empty CI/CD section with `status: error`.

## What Changes

- Catch `ModelAPIError` and `UserError` in `generate_review_narrative()` so model API timeouts, connection errors, and HTTP errors fall back cleanly to the deterministic data-only narrative and increment `devops_cli_project_review_narrative_total{result="fallback"}`.
- Update `collect_ci_cd()` in `src/devops_cli/roadmap/project_review/cicd.py` to try the combined range first (preserving single-query efficiency on small repositories), and when the listing exceeds the 10-page / 1,000-run cap, slice the review window into daily ranges and the historical baseline into evenly spaced slices with bounded per-slice pages, deduplication by run id, and a transparent sampling note in `reason`.
- Display any non-empty `ci.reason` in `build_ci_cd_context()` when `ci.status` is `OK` so stratified sampling is explicit to human readers.

## Capabilities

### Modified Capabilities
- `roadmap-project-review-page`: Narrative fallback handles `ModelAPIError` and `UserError`, and CI/CD collection slices high-volume windows past GitHub's 1,000-run pagination cap with bounded per-slice sampling.

## Impact

- `src/devops_cli/roadmap/project_review/narrative.py`
- `src/devops_cli/roadmap/project_review/cicd.py`
- `src/devops_cli/roadmap/project_review/presentation.py`
- `tests/roadmap/project_review/test_narrative.py`
- `tests/roadmap/project_review/test_review_presentation.py`

## Feasibility

Verified directly against a live `2026-W50` run on `dan-petty/devops-cli`:
- `generate_review_narrative()` raised `pydantic_ai.exceptions.ModelTimeoutError: Request timed out.` after 116.2 s.
- `GET /repos/dan-petty/devops-cli/actions/runs?status=completed&created=2026-11-09T00:00:00Z..2026-12-14T00:00:00Z&per_page=100` returned `total_count=2500` and failed with `GitHubUnreadError` (`runs past 10 pages`). Single days on this repository have 1,004 to 1,891 completed runs (~2 s per 100-run page).

## Existing Tool Considered

No external library wraps GitHub Actions run time-slicing for `devops_cli.github.session.PagedSession` or `pydantic_ai` fallback handlers inside `narrative.py`. Reusing the existing `PagedSession.pages` iterator and `pydantic_ai.exceptions` hierarchy costs <100 lines of Python and keeps zero new dependencies.
