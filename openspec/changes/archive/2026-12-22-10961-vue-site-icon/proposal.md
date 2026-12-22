# Proposal: #10961

## Why
A built Vue docs site had no icon file and no `<link rel="icon">` tag, so every page load triggered a 404 for `favicon.ico`.

## What Changes
- Write `assets/icon.svg` (brand block cursor SVG using light/dark `--color-phosphor` token fills via `prefers-color-scheme: dark`) in `_write_site_outputs` of `src/devops_cli/docs/vue_pages.py`.
- Link `<link rel="icon" type="image/svg+xml" href="{root_prefix}assets/icon.svg">` from every built HTML page in `_render_page_html`.
- Add `tests/docs/test_vue_site_icon.py` verifying file emission, relative links from root and nested pages, and `>= 3:1` contrast against both light and dark surface tokens.

## Capabilities
- `vue-docs-site-icon`: Emits and links a theme-aware SVG icon in built Vue docs sites.

## Impact
Eliminates `favicon.ico` 404 console errors and shows the phosphor block cursor icon in browser tabs.

## Feasibility
Verified light/dark `--color-phosphor` (`#1d6a3a` / `#7ed99b`) and `--color-surface` (`#f6f6f3` / `#1f1f1d`) tokens in `docs_site_css()`.

## Existing Tool Considered
No external tool is needed; one small inline-styled SVG file covers all modern browsers.
