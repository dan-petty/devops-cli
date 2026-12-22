# Proposal: #10962

## Why
The review of #10946 left four small faults in the Vue docs page frame and its tests: the sidebar collapsed the text column at 640 px, the contrast test checked a fixed subset of selectors, the Google Fonts URL was duplicated in `test_vue_pages.py`, and `_EXTERNAL_ASSET_RE` depended on attribute order. Footer separators could also wrap onto a new line start at 400 px and table cells could wrap below readable widths.

## What Changes
- Move the two-column `.docs-site__grid` sidebar breakpoint in `src/devops_cli/design/css/docs-site.css` from `breakpoint.md` (`40rem`) to `breakpoint.lg` (`75rem`) so 640 px stays full width.
- Add `overflow-wrap: normal; word-break: normal;` on `.docs-site__table th, .docs-site__table td`.
- Export `FONTS_HREF` from `src/devops_cli/docs/vue_pages.py` and import it in `tests/docs/test_vue_pages.py`.
- Use `&nbsp;·` for footer separators in `src/devops_cli/docs/vue_pages.py`.
- Make `_EXTERNAL_ASSET_RE` match `<link>` stylesheet attributes in any order and add a regression test.
- Expand contrast selectors in `tests/docs/test_vue_site_layout.py` to cover `h2`–`h4`, kicker, list items/markers, hot keys, and search results, and accept `_BREAKPOINT_LG`.

## Capabilities
- `docs-site`: responsive Vue page frame and resilient frame tests.

## Impact
- Better readability at 640–1199 px and 400 px.
- One shared `FONTS_HREF` source for Vue docs rendering and tests.

## Feasibility
Confirmed against `src/devops_cli/design/css/docs-site.css`, `src/devops_cli/docs/vue_pages.py`, `tests/docs/test_vue_pages.py`, and `tests/docs/test_vue_site_layout.py`.

## Existing Tool Considered
None: local CSS, HTML rendering, and test fixes only.
