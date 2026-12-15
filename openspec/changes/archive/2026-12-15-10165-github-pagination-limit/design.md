# Design: Raise DEFAULT_GH_MAX_PAGINATED_PAGES to 500 (#10165)

## Context

`GitHubSession._follow` caps `rel="next"` pagination at `DEFAULT_GH_MAX_PAGINATED_PAGES` to stop infinite link loops. At 100 items per page, `100` pages covers 10,000 items. Repositories exceeding 10,000 combined issues and pull requests hit this cap on any full `state=all` bootstrap or 24-hour snapshot refresh.

## Decisions

1. Set `DEFAULT_GH_MAX_PAGINATED_PAGES = 500` (50,000 items at `per_page=100`), giving 5x headroom while preserving fail-closed protection against cyclic `Link` headers.
2. Keep `max_pages` override parameter unchanged for callers that need a smaller explicit bound.
