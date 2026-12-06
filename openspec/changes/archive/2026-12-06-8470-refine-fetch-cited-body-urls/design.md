# Design

## Decisions

- **Run `_fetch_cited_body_urls` with a separate `PageFetch` budget per round**: Passing a dedicated `PageFetch(TOOLSET_REFINE, named=named_urls(item.title, current_body))` alongside an `attempted` set ensures cited body URLs use the exact `PageFetch` security gates (`https` only, SSRF public IP check, char cap, metrics emission), never consume the model's `fetch_page` allowance, and cap total named-URL fetches across initial and revised proposals at `CONST_ROADMAP_PAGE_FETCH_MAX` (3).
- **Normalize URLs in `_url_allowed`**: Comparing `normalize_url` across `_is_valid_source` and `sanitize_text` ensures a trailing slash on a cited URL matches the normalized fetched URL cleanly.
- **Keep current rule when `browser.url` is unset or repo is private (`web.fetch` is False)**: `body_pages` is `None`, so zero named-URL fetches run.

## Rejected alternatives

- **Accept every URL present in the item body without fetching**: Dead or private links would count as verified sources.
- **Raise `CONST_ROADMAP_PAGE_FETCH_MAX` on the model's `PageFetch` instance**: The model can still spend extra fetches on other pages while leaving a cited body URL unverified.
