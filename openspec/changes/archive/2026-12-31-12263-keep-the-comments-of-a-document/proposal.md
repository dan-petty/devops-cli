# Proposal

## Why

Two faults of the Vue docs site were there before the picture pair and the 404 page of #12261, and the
reviews of that pull request found them. This change closes #12263.

The renderer of the Vue site parses each page with `html: False`
(`src/devops_cli/docs/vue_pages.py:840`), so an HTML comment of a page is a paragraph of text on the
published site. `docs/index.md` gives the line `<!-- GENERATED_INDEX_START -->` as a paragraph, and the
page `docs/adr/` gives `<!-- ADR_INDEX_START -->`. A comment that holds an empty line is worse: the
site shows its text as reading text, and the renderer makes a picture of a comment an `<img>` that the
browser loads. An author who hides text with a comment does not hide it from the site. A probe of this
checkout with `uv run devops docs site build --renderer vue --strict -o .data/agent/site-probe` writes
each of those two markers into its page, and the strict build reports no defect, because
`_html_block_tag` (`src/devops_cli/docs/vue_pages.py:791`) reads a comment as no tag (#10979).

`_write_site_outputs` (`src/devops_cli/docs/vue_pages.py:708`) writes `index.html` for a repository
that holds no `README.md` or `index.md` from the body of the first page. The body holds the addresses
that the page key of that page gives. For a repository whose first page is `docs/guide/a.md`, the home
page of the site holds `href="../../../docs/guide/b/"` and a picture address that the root of the site
does not hold, so the reader of the home page cannot open the page and the picture does not load.

## What Changes

- The Vue renderer reads raw HTML with the HTML rules of `markdown-it-py` and emits no text for an HTML
  comment, in an html block and in an inline comment of a line. The text of the comment reaches neither
  the page nor the search index.
- A comment that a page holds in a code span or in a code block stays on the page, because the parser
  reads it as code and not as HTML.
- Each raw HTML tag that is no comment stays escaped text on a page without `--strict`, as `html: False`
  showed it before.
- The strict check and the renderer then read a comment in the same way: no tag for the check, no text
  for the page.
- The site build writes `index.html` from the first page rendered with the empty page key, so each
  relative address of that page starts at the root of the site. The renderer computes a relative
  picture address of a repository file from the page key as well.
- `docs/SDLC.md` states the rule that the renderer now holds: a comment gives no text.
- One requirement of `docs-site` changes its sentence about the parse of raw HTML, and four
  requirements join it.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: the strict build requirement states how the renderer reads raw HTML and a comment; new
  requirements state that a comment gives no page or search text, that a comment inside code stays,
  that a raw HTML tag of a non-strict build stays escaped text, and that the home page of a repository
  with no home document renders its first page from the site root.

## Impact

`src/devops_cli/docs/vue_pages.py`, `docs/SDLC.md`, and two new test files under `tests/docs/`. No new
dependency, no new command, no new option, no new message and no change of `devops docs generate`. The
renderer reads the same Markdown with the same options as the strict check reads it, except the escape
of raw HTML, which stays the work of its own two render rules.

## Feasibility

The premise was confirmed against this checkout:

- `src/devops_cli/docs/vue_pages.py:840` builds the renderer as
  `MarkdownIt("gfm-like", {**_MARKDOWN_OPTIONS, "html": False})`, and line 816 builds the tokenizer of
  the raw HTML check with `"html": True`. `_html_block_tag` at line 791 returns `""` for a comment, so
  the strict check reports no defect for one.
- A probe of the plan run with `markdown-it-py` 4.3.0 (`uv.lock:2153`) on a page that holds
  `<!-- GENERATED_INDEX_START -->` on its own line, a comment of two lines with an empty line and a
  picture in it, an inline comment in a line and comment syntax in a code span and in a fence returns
  these paragraphs with `html: False`: `<p>&lt;!-- GENERATED_INDEX_START --&gt;</p>`,
  `<p>&lt;!--` with `<img src="pic.png" alt="alt" />`, and `<p>After &lt;!-- inline comment --&gt;
  end</p>`. The same probe with `html: True` returns the tokens `html_block` (line 2 to 3 and line 6 to
  11), `html_inline` (the inline comment), `code_inline` and `fence` (the two comments inside code).
- `build_vue_docs_site()` on a temporary repository that holds only `docs/guide/a.md`, `docs/guide/b.md`
  and `docs/guide/pic.png`, with `a.md` holding `[b](b.md)` and `![p](pic.png)`, writes
  `<a href="../../../docs/guide/b/">` and `<img src="pic.png" alt="p" />` into `index.html`, and
  writes the comment text of `a.md` into the page `docs/guide/a/index.html` and into the `excerpt` of
  `search-index.json`.
- `_render_page_html` (`src/devops_cli/docs/vue_pages.py:565`) computes the prefix of the stylesheet,
  the script, the search index and the home link from `page.url_key`, so the frame of `index.html` is
  already at the root; only the body of the copied page keeps the addresses of its own page key.

**Premise verdict:** holds

## Existing Tool Considered

The alternatives check of 2026-12-31 in the body of #12263 gives the verdict `in-use` for
`markdown-it-py` (MIT): the project already parses every page with it, and the issue says no new tool
is necessary. Its token stream covers the drop of a comment and separates it from code; it gives no
rewrite of the addresses of the home page, and the change handles that lack by rendering the first page
again with the empty page key, through the renderer the project already has.

The change builds no parser and adds no dependency. It deletes the copy of the first page that
`_write_site_outputs` builds at `src/devops_cli/docs/vue_pages.py:711` from the body and the excerpt of
the first page, which becomes a render of that page with the empty page key.
