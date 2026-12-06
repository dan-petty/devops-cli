# Proposal: #8470

## Why

Refine accepts a web URL in `allowed_urls` only when it is an alert URL or was returned by a web search or model `fetch_page` call in the same round. When a proposal's `fact` cites an URL already named in the issue body (`named_urls`), if the investigation model does not fetch it (or no search returns it), refine marks the fact `(missing verified source)`, counts a `missing_source` failure, and eventually stops the item at `failed` (`33` of `82` refine failure lines over 7 days to 2026-12-03, e.g. `#5308`).

## What Changes

- Add `_url_allowed` and `_fetch_cited_body_urls` in `src/devops_cli/roadmap/refine/refine.py` using `PageFetch` (`named_urls`) with a separate round counter capped at `CONST_ROADMAP_PAGE_FETCH_MAX` (3), keeping the investigator's `fetch_page` budget intact and no-oping when `browser.url` is unset.
- Normalize cited and allowed URLs with `normalize_url` in `_is_valid_source`, `_fetch_cited_body_urls`, and `sanitize_text` so trailing-slash differences match.
- Document the named-URL fetch rule and separate cap in `docs/roadmap/refine.md`.
- Add 6 tests covering auto-fetch without model fetches, empty/failed fetch staying open, unlisted URL refusal, trailing-slash normalization, page-fetch-off fallback, and round cap separation in `tests/roadmap/refine/test_roadmap_refine_investigation.py`.

## Capabilities

- `roadmap-page-fetch`

## Impact

- Facts citing valid https URLs from the issue body verify automatically before failing `(missing verified source)` while rejecting dead, private, non-https, or unlisted URLs and capping named-URL fetches at `CONST_ROADMAP_PAGE_FETCH_MAX` per round.

## Feasibility

- Verified directly against `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/page_fetch.py`, `src/devops_cli/ai/web_search.py` (`normalize_url`), and fail-first runs in `tests/roadmap/refine/test_roadmap_refine_investigation.py`.

## Existing Tool Considered

Uses the repository's existing `PageFetch` and Playwright browser server (ADR 0045) to fetch and enforce HTTPS-only, public-address, and char-limit guards (~0 extra dependencies; ~50 lines in `refine.py`).
