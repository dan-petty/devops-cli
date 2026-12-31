# Design

## Context

`src/devops_cli/docs/vue_pages.py` reads each page twice with `markdown-it-py`:

- the check of raw HTML (`_raw_html_tags`, line 810) builds the parser with `"html": True` at line 816,
  so a comment is an `html_block` or an `html_inline` token, and `_html_block_tag` (line 791) reads it
  as no tag;
- the renderer (`_render_markdown_pages`, line 840) builds the parser with `"html": False`, so the two
  HTML rules of the parser never run and a comment is paragraph text.

`_render_markdown_pages` also gives each page its key (`_md_to_url_key`, line 232) and rewrites each
relative link to a page of the site with `_rewrite_internal_md_links` (line 290), which computes the
address from the page key (`_relative_href`, line 284). The article of a page is the only part of a
page that holds such an address: `_render_page_html` (line 565) computes the prefix of the stylesheet,
the script, the search index and the home link from `page.url_key` itself, so the frame of a page is
correct at any depth.

## Goals / Non-Goals

**Goals:**

- No text of an HTML comment of a page in the page HTML and in the search index.
- A comment inside code stays on the page.
- The strict check and the renderer read a comment in the same way.
- `index.html` of a repository with no `README.md` or `index.md` holds the addresses of the first page
  from the root of the site, for a link and for a relative picture.

**Non-Goals:**

- A raw HTML tag of a page is still a defect under `--strict` and a warning without it.
- The change copies no file into the site and adds no picture support of its own.
- The Zensical renderer does not change.

## Decisions

### The renderer reads raw HTML and drops the text of a comment

The renderer builds its parser with `"html": True` and installs two render rules, one for `html_block`
and one for `html_inline`. Each rule takes the token content and:

1. removes each comment, that is each `<!--` with the text up to and including its `-->`, which is the
   comment of CommonMark; a `<!--` with no `-->` is no comment and stays;
2. gives the empty text when no text remains;
3. escapes the remaining text and gives it as text: a paragraph for an `html_block`, plain text for an
   `html_inline`.

The escaping in step 3 keeps the boundary of `html: False`: no raw HTML of a page becomes an element of
the site, and a raw HTML tag that the strict check reports stays the text that the reader sees. A
comment inside a raw HTML block (`<div><!-- note --></div>`) loses the comment and keeps the escaped
tags, which is what the browser showed under `html: True`.

Proof of the token stream, from the probe below: `html_block` covers a comment on its own line and a
comment of several lines with an empty line; `html_inline` covers a comment between two words of a
line; the parser gives `code_inline` for a comment in a code span and `fence` for a comment in a code
block, so steps 1 to 3 do not touch code.

One `html_block` token can hold a comment and other text: `<!-- c --> text` on one line is one
`html_block` token with the content `<!-- c --> text`. Step 1 therefore removes only the comment and
keeps `text`; a rule that gives the empty text for each token whose content starts with `<!--` loses
that word.

### A page renders from an explicit page key

`_render_markdown_pages` renders the article of one page from the page text, the path of the page and
the page key, in one step that a second caller can run with another key. `build_vue_docs_site` uses
that step with the key of the page for each page, and once more with the empty key for the first page
when no page holds the empty key; `_write_site_outputs` writes that article into `index.html` in place
of the copy of the first page body at line 708 to 728. The title, the section and the excerpt of the
home page stay as they are today, because the search index and the title of the home page are not part
of this change.

With an empty key, `_relative_href("", "docs/guide/b/")` returns `docs/guide/b/`, and the same call
with the key `docs/guide/` returns `../../../docs/guide/b/`, which is the address that reaches outside
the site today.

### A relative picture address of a repository file follows the page key too

`_rewrite_internal_md_links` (line 290) rewrites an `href` to a page of the site. A relative `src` of a
picture is not addressed by the page key at all today: the image rule of the parser copies the
destination of the page text into `src`, and the address of `![p](pic.png)` in `docs/guide/a.md` is
`pic.png` in both `docs/guide/a/index.html` and the home page, where it points at `<root>/pic.png`.

A new function `_address_images` changes the image token before the render, so the renderer escapes the
address as each other attribute. When the path that the page directory and the relative `src` give is a
file of the repository, the path of the address becomes `_relative_href(page_key, path)`, and the query
and the fragment stay. With the empty key, `![p](pic.png)` of `docs/guide/a.md` gives
`docs/guide/pic.png`, which is the repository path of the picture, and the address of the page itself
gives `../../docs/guide/pic.png`, which resolves to the same file.

The condition that the path is a file of the repository keeps the rewrite away from an address that the
renderer already computed from the page key: an address that holds `docs/guide/pic.png` in a page of
`docs/guide/` gives `docs/guide/docs/guide/pic.png`, and no repository holds that file, so the address
stays as the renderer wrote it. A page of a repository that holds no site address (`resolved_url`
empty) is the only case that keeps a relative picture address; with an address,
`_rewrite_page` (`src/devops_cli/docs/site.py:483`) turns the picture destination into a GitHub link
before the page renders.

## Proof of the fault

`markdown-it-py` 4.3.0 (`uv.lock:2153`) on this page text:

````text
Intro

<!-- GENERATED_INDEX_START -->

Body

<!--
one line comment with ![alt](pic.png)

second paragraph in the comment
-->

After <!-- inline comment --> end

Code: `<!-- keep -->`

```html
<!-- block comment in fence -->
```
````

gives these paragraphs with `html: False`:

```html
<p>Intro</p>
<p>&lt;!-- GENERATED_INDEX_START --&gt;</p>
<p>Body</p>
<p>&lt;!--
one line comment with <img src="pic.png" alt="alt" /></p>
<p>second paragraph in the comment
--&gt;</p>
<p>After &lt;!-- inline comment --&gt; end</p>
<p>Code: <code>&lt;!-- keep --&gt;</code></p>
```

and these tokens with `html: True`:

```text
html_block [2, 3] '<!-- GENERATED_INDEX_START -->\n'
html_block [6, 11] '<!--\none line comment with ![alt](pic.png)\n\nsecond paragraph ...'
inline [12, 13] -> html_inline '<!-- inline comment -->'
inline [14, 15] -> code_inline '<!-- keep -->'
fence [16, 19] '<!-- block comment in fence -->\n'
```

Sample source: `uv run python -c "from markdown_it import MarkdownIt; print([(t.type, t.content) for t in MarkdownIt('gfm-like', {'html': True}).parse('<!-- c -->\n\na <!-- d --> b\n')])"` gives `[('html_block', '<!-- c -->\n'), ('paragraph_open', ''), ('inline', 'a <!-- d --> b'), ('paragraph_close', '')]`; the token types of the architecture page of https://markdown-it-py.readthedocs.io/en/latest/architecture.html name the `html_inline`, `code_inline` and `fence` tokens of the same stream.

The build of this checkout with `uv run devops docs site build --renderer vue --strict -o
.data/agent/site-probe` exits 0 and writes the marker text of `docs/index.md` and of `docs/adr/` into
`docs/index.html` and `docs/adr/index.html`: the two files that `grep -rl GENERATED_INDEX_START
.data/agent/site-probe` and `grep -rl ADR_INDEX_START .data/agent/site-probe` name. The strict check
reports no defect for them.

`build_vue_docs_site()` on a temporary repository that holds only `docs/guide/a.md` (`# A`, a comment,
`[b](b.md)` and `![p](pic.png)`), `docs/guide/b.md` and `docs/guide/pic.png` writes
`<a href="../../../docs/guide/b/">` and `<img src="pic.png" alt="p" />` into `index.html`, and writes
the text of the comment into the article of `docs/guide/a/index.html` and into `excerpt` of
`search-index.json`.

## Risks / Trade-offs

- The renderer now reads raw HTML, so a missing escape in one of the two render rules puts raw HTML of
  a page into the site. The rule escapes each text that steps 1 and 2 leave, and a test of a
  non-strict build with a `<script>` block fails when a rule gives the raw content.
- The address of a relative picture of a page of `docs/` changes its text (from `pic.png` to
  `../../docs/guide/pic.png`). It resolves to the same file, and a test asserts the resolution.
- `_render_markdown_pages` needs `repo_root` for the picture condition, and one more parse of the first
  page for `index.html`. `_LinkFinder` (`src/devops_cli/docs/site.py:501`) is not part of the rewrite,
  so the picture condition costs one `Path.is_file()` for each picture of a page.
- Another open pull request rewrites `_render_markdown_pages`, `_render_page_html` and
  `_write_site_outputs` for the picture block and the 404 page. The tasks name those functions and not
  a line of them; the renderer rule belongs in the one parser that renders a page, and the home page
  render belongs where that parser is called with a page key.

## Rejected alternatives

- **Remove comments from the page text with a regular expression before the parse.** The expression
  also matches the comment syntax inside a code span and inside a fenced code block, which the parser
  gives as `code_inline` and `fence` (probe above), so the requirement "A comment inside code stays on
  the page of the Vue site" would fail. It also disagrees with `_html_block_tag` (line 791), which
  reads a comment through the parser.
- **Keep `html: False` and delete the comment ranges of the page text with the offsets of an
  `html: True` token stream.** An inline comment can span lines (a probe gives one `html_inline` token
  with the content `<!-- multi\nline -->`), and the `content` of an inline token is the text of the
  paragraph after the block parser removes the container markers (a blockquote gives the content
  `quoted <!-- inline --> tail\nmore` from the lines `> quoted <!-- inline --> tail` and `> more`), so
  an offset in the token content is not an offset of the page text. The renderer would need a second
  mapping of offsets and would still miss a comment inside a container.
- **Copy the HTML of the first page and rewrite its addresses.** `_render_page_html` (line 565) builds
  the prefix of the stylesheet, the design stylesheet, the fonts, the icon, the script, the search
  index, the home link and each navigation link from the page key, and `_relative_href` (line 284)
  builds the navigation link of each page of the site. A rewrite of the copied HTML must find each of
  those addresses and each address in the article, and misses one when a page holds a form of link
  that this change did not name. A render with the empty key gives all of them in one step.

## Open questions

None.
