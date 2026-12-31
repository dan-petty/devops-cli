# Proposal: #12293

## Why

The Vue docs renderer changes each link to a page of the site with a regular expression over the rendered HTML. `_MD_LINK_RE` (`src/devops_cli/docs/vue_pages.py:77`) and `_rewrite_internal_md_links` (`src/devops_cli/docs/vue_pages.py:384`) write the page address into `href="..."` with no escape. A document name with a quote character ends the attribute, and the text after the quote becomes a new attribute of the link, such as an `onclick` handler. #12293 reports this defect.

Both renderers also read each link destination with `urlsplit` and catch no error. A link with an invalid host stops the docs build with a bare `ValueError: Invalid IPv6 URL` and names no page and no link. The call sites are `_rewrite_internal_md_links` (`src/devops_cli/docs/vue_pages.py:389`), `_address_images` (`src/devops_cli/docs/vue_pages.py:410`), `_GitHubLinks.target` (`src/devops_cli/docs/site.py:487`), `_names_an_image` (`src/devops_cli/docs/site.py:587`) and `_missing_anchor` (`src/devops_cli/docs/vue_pages.py:1218`).

#12270 gave each image its address in the `markdown-it` token, so the renderer escapes the attribute (`_address_images`, `src/devops_cli/docs/vue_pages.py:402`). The link path did not take that pattern, and its regular expression stays.

## What Changes

- Delete `_MD_LINK_RE` and `_rewrite_internal_md_links`. A new `_address_links` sets the destination of each `link_open` token of a page, as `_address_images` does for images. The `markdown-it` renderer escapes the `href` attribute of the token.
- Add one helper `_split_destination` in `src/devops_cli/docs/site.py` that returns the parts of a link destination, or `None` when `urlsplit` raises `ValueError`. Each of the five call sites above uses it in place of a bare `urlsplit`.
- Add the record `MalformedLink` (the page and the link) and the field `SiteDefects.malformed_links`. Both renderers keep the link as it is and record one finding for each page and link: the Vue build reports them in `SiteDefects.malformed_links`, and the Zensical stage returns them in `StagedSite.malformed_links`, which `build_site` copies into the report.
- Add the message `site_malformed_link` to `src/devops_cli/lang/en/messages.py` and print one warning for each finding in `devops docs site build`.
- Fits one pull request.
- The plan leaves out a test of the absent regular expression, because `docs/TESTING.md` gives no test for a name that must stay absent. The tests build a site with the document name that the issue gives and parse the built HTML.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: the Vue build escapes each rewritten link address, and both renderers keep a link with an invalid host unchanged and report it with its page.

## Impact

- Changed source: `src/devops_cli/docs/site.py`, `src/devops_cli/docs/vue_pages.py`, `src/devops_cli/commands/docs.py`, `src/devops_cli/lang/en/messages.py`.
- Tests: `tests/docs/test_vue_pages.py`, `tests/docs/test_site.py`.
- New field `SiteDefects.malformed_links` and `StagedSite.malformed_links` in the JSON of `devops docs site build`; no option and no default changes.
- No new dependency and no new network egress. Every proof runs offline against repository files.

## Feasibility

**Premise verdict:** holds

- A run in this checkout on 2026-12-31 with Python 3.15.3 and `markdown-it-py` 4.0.0 called `_rewrite_internal_md_links` with the inputs of the issue. Step 1 returned `<a href="x" onclick="alert(1)/">x</a>`. Step 2 raised `ValueError: Invalid IPv6 URL`.
- The same checkout called `_GitHubLinks.target("http://[foo:bar]/x.md", "README.md", image=False)` and `_names_an_image("http://[foo:bar]/x.md")`. Both raised `ValueError: Invalid IPv6 URL`, so the Zensical stage stops on the same link.
- `MarkdownIt("commonmark").render('[x](docs/x%22%20onclick=%22alert%281%29.md)')` wrote the percent-encoded destination, and `MarkdownIt("commonmark").parse('[x](docs/a.md)')` gave one `link_open` token with the attribute `{'href': 'docs/a.md'}`. The token path of `_address_images` (`src/devops_cli/docs/vue_pages.py:402`) is the pattern that the links will use.
- The change needs no cluster, metric store or provider account. Every proof runs offline against the repository files and the local renderer.

## Existing Tool Considered

The alternatives check in #12293 gives the verdict `none` and names no tool. The Python standard library `html` escaping and the existing `markdown-it-py` renderer, which escapes each token attribute with `escapeHtml`, cover the need. Written cost to build, keep and fix the local change: about 1,000 tokens and under 1 hour of elapsed time.

- Internal code deleted: `_MD_LINK_RE` (`src/devops_cli/docs/vue_pages.py:77`) and `_rewrite_internal_md_links` (`src/devops_cli/docs/vue_pages.py:384`), which the `_address_links` token path replaces.
