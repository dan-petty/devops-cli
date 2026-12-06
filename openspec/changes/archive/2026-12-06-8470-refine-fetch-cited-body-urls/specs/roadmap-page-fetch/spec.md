## ADDED Requirements

### Requirement: Refine fetches cited body URLs before marking a fact missing source
When `browser.url` is configured (`web.fetch` is active), refine SHALL automatically fetch each `https` URL that an unverified `fact` answer cites and that the item text names (`named_urls`), using `PageFetch` rules and a separate round limit equal to `CONST_ROADMAP_PAGE_FETCH_MAX` (3), and SHALL accept fetched URLs after `normalize_url` matching without consuming the model's `fetch_page` calls.

#### Scenario: Cited body URL verifies without model fetch
- **WHEN** the item body names an `https` URL, a proposal `fact` cites only that URL, and `PageFetch` returns non-empty text for it
- **THEN** the fact validates with no `(missing verified source)` error and zero investigation `fetch_page` calls run

#### Scenario: Empty or failed cited body URL stays open
- **WHEN** a cited body URL returns empty text or fails to fetch
- **THEN** the fact remains open with `(missing verified source)`

#### Scenario: Unlisted URL is not fetched and trailing slash matches
- **WHEN** a `fact` cites a URL not in `named_urls`
- **THEN** refine sends no fetch for it, and when a cited `named_urls` URL carries a trailing slash matching a normalized fetched URL, it validates and keeps its source

#### Scenario: Named URL fetches keep a separate round limit and stay off without browser.url
- **WHEN** an item body names more than 3 cited URLs or `browser.url` is unset
- **THEN** auto-fetching stops at 3 without consuming the model's 3 `fetch_page` calls, and sends zero requests when `browser.url` is unset
