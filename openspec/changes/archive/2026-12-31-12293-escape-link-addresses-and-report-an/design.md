# Design

## Context

See `proposal.md` for the motivation.

The Vue build renders one page in `_render_page_article` (`src/devops_cli/docs/vue_pages.py:1099`). It parses the Markdown to `markdown-it` tokens, calls `_address_images` (`src/devops_cli/docs/vue_pages.py:402`) on the tokens, renders them, and then calls `_rewrite_internal_md_links` (`src/devops_cli/docs/vue_pages.py:384`) on the rendered HTML. That last step matches `href="..."` with `_MD_LINK_RE` (`src/devops_cli/docs/vue_pages.py:77`) and writes the page address back into the HTML with no escape.

Five call sites read a link destination with `urlsplit`: `_rewrite_internal_md_links` (`src/devops_cli/docs/vue_pages.py:389`), `_address_images` (`src/devops_cli/docs/vue_pages.py:410`), `_GitHubLinks.target` (`src/devops_cli/docs/site.py:487`), `_names_an_image` (`src/devops_cli/docs/site.py:587`) and `_missing_anchor` (`src/devops_cli/docs/vue_pages.py:1218`). Each of them lets `ValueError` out. A probe of this checkout on 2026-12-31 returned `ValueError: Invalid IPv6 URL` from `_rewrite_internal_md_links`, from `_GitHubLinks.target` and from `_names_an_image` for `http://[foo:bar]/x.md`.

`SiteDefects` (`src/devops_cli/docs/site.py:148`) holds `raw_html` and `missing_anchors`; `devops docs site build` prints one warning for each of their records (`src/devops_cli/commands/docs.py:273`).

## Goals / Non-Goals

**Goals:**

- A rewritten link address goes through the `markdown-it` renderer, which escapes the `href` attribute.
- No renderer stops with a bare `ValueError` on a link destination whose host `urlsplit` rejects.
- Both renderers keep such a link as it is and record one finding with its page and its link.

**Non-Goals:**

- Change the address of a link whose host `urlsplit` accepts.
- Change the strict mode of either renderer.
- Change the `urlsplit` calls that read no Markdown link destination, such as `_expand_nav_mapping` (`src/devops_cli/docs/vue_pages.py:427`).

## Decisions

### Decision: rewrite link destinations on `link_open` tokens and delete the regular expression

`_address_links(tokens, page_md=..., page_key=..., md_to_key=..., malformed=...)` reads the `href` of each `link_open` child token of a page, as `_address_images` reads `src` of each `image` token. It keeps a link with a scheme, a host, no path, or a path that starts with `/`, and a link to no published page. For each other link it sets `attrs["href"]` to `_relative_href(page_key, md_to_key[target])` and the fragment.

The renderer escapes the token attribute with `escapeHtml` (markdown-it-py 4.0.0, `markdown_it/renderer.py`, `renderAttrs`), so a page address with a quote character becomes `&quot;` and adds no attribute. `MarkdownIt("commonmark").parse('[x](docs/a.md)')` returns one `link_open` token with `{'href': 'docs/a.md'}` (probe of 2026-12-31), which is the attribute that the function rewrites.

`_address_links` runs in `_render_page_article` before `renderer.renderer.render`, beside `_address_images`. `_MD_LINK_RE` and `_rewrite_internal_md_links` are deleted.

### Decision: one guard around `urlsplit` that returns `None`

A new `_split_destination(destination: str) -> SplitResult | None` in `src/devops_cli/docs/site.py` calls `urlsplit` on the destination with the surrounding `<` and `>` removed and returns `None` when `urlsplit` raises `ValueError`. The five call sites above use it:

- `_address_images` keeps an image whose destination it returns `None` for.
- `_address_links` keeps a link whose destination it returns `None` for.
- `_GitHubLinks.target` returns `None` and records the finding, so `_rewrite_page` keeps the destination text.
- `_names_an_image` returns `False`, so a link with a malformed host is a link.
- `_missing_anchor` returns `None`, so a link with a malformed host is no missing-anchor finding.

`markdown-it` percent-encodes the `[` of `http://[foo/x.md` to `http://%5Bfoo/x.md`, which `urlsplit` accepts. The tests of both renderers use `http://[foo:bar]/x.md`, which `urlsplit` rejects in the raw text and in the token.

### Decision: one `MalformedLink` record per page and link

New model:

```python
class MalformedLink(BaseModel):
    page: str
    link: str
```

with `model_config = ConfigDict(frozen=True, extra="forbid")`, as `MissingAnchor` (`src/devops_cli/docs/site.py:138`). `SiteDefects` gains `malformed_links: list[MalformedLink] = Field(default_factory=list)`.

The finding has one source: `_rewrite_page` (`src/devops_cli/docs/site.py:503`). Both renderers call it, and it reads the raw text of the page, so both give the same page and the same link. `_GitHubLinks` holds the findings in the list `malformed`; the Vue build and the stage collapse it with `dict.fromkeys`, so one page that holds the same malformed link twice gives one finding. `_address_links`, `_address_images`, `_missing_anchor` and `_names_an_image` only keep such a link and record nothing, so the token text and the raw text cannot make two findings for one link.

`StagedSite` gains `malformed_links: list[MalformedLink] = Field(default_factory=list)`, and `build_site` copies `staged.malformed_links` into the `defects` that it returns (`src/devops_cli/docs/site.py:361`).

### Decision: one warning per finding in the command

`devops docs site build` prints one warning for each `SiteDefects.malformed_links` record through a new message `site_malformed_link` in `src/devops_cli/lang/en/messages.py`, beside `site_missing_anchor` (`src/devops_cli/lang/en/messages.py:1529`). The message names the page and the link. Neither renderer raises in strict mode, because the issue accepts a link that stays unchanged.

## Rejected alternatives

- **Escape only the regular-expression match with `html.escape`**: rejected because it keeps a regular expression over rendered HTML (`_MD_LINK_RE`, `src/devops_cli/docs/vue_pages.py:77`). A link with a quote in the destination also breaks the `[^"]+` match, and the attribute text after the match stays in the page. The issue asks for the token change that #12270 made for images (`_address_images`, `src/devops_cli/docs/vue_pages.py:402`).
- **Raise `DocsSiteError` with the page and the link**: rejected because one malformed link stops the whole docs build. The issue accepts a link that stays as it is.
- **Keep the link with no report**: rejected because it hides the malformed link. The issue asks the build to report an invalid host.
- **A catch in each of the five call sites**: rejected because the five sites would then decide differently. Once such a link is no missing-anchor finding and once it is no image, so the two renderers keep the same link the same way.

## Risks / Trade-offs

- A token rewrite runs before the heading ids and the scroll boxes are named (`src/devops_cli/docs/vue_pages.py:1113`), so the address is in the HTML before those steps. Neither step reads an `href`.
- `_GitHubLinks.malformed` keys on the raw destination text. Two spellings of one malformed link, such as one with a fragment, give two findings. That is the intent: the finding names the text of the link.
- The finding of the Vue build needs a repository URL: `_rewrite_page` runs only when the build has an address of the repository. A repository with no origin URL and no `zensical.toml` has no link change and no finding.

## Open Questions

None.
