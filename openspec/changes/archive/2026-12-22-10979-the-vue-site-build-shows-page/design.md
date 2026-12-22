# Design

## Context

`build_vue_docs_site()` (`src/devops_cli/docs/vue_pages.py:661`) discovers the published Markdown
pages (`_discover_markdown_files`, `:164-177`), copies them to the stage, rewrites their links
(`:695-703`) and renders each one in `_render_markdown_pages()` (`:627-658`). That function
creates one renderer for all pages:

```
renderer = MarkdownIt("gfm-like", {"html": False, "linkify": False, "typographer": False})
```

at `src/devops_cli/docs/vue_pages.py:631`. With `html: False` the parser has no HTML block rule
and no HTML inline rule, so each raw HTML tag of a page becomes text that the renderer escapes.
The build then checks the built pages for two defects (`SiteDefects` at
`src/devops_cli/docs/site.py:112-119`): a page outside the nav and a page without the build
commit. `--strict` raises `DocsSiteError` on either (`vue_pages.py:718-723`), and
`devops docs site build` prints a warning for each defect when `--strict` is off
(`src/devops_cli/commands/docs.py:254-257`). No check reads the Markdown source for HTML.

The probes of the checkout on 2026-12-22 (`b5fc7aad8`, Python 3.15.3, markdown_it 4.3.0):

- `MarkdownIt("gfm-like", {"html": False, "linkify": False, "typographer": False}).render('<div>\nx\n</div>')`
  prints `<p>&lt;div&gt;\nx\n&lt;/div&gt;</p>`.
- The same parser renders `<!-- a comment -->` as `<p>&lt;!-- a comment --&gt;</p>`.
- The tokenizer with `html: True` over the 179 published pages of this repository gives 13 raw
  HTML tokens: 10 HTML comment blocks in 4 pages and 3 inline tags (`docs/CLI_REFERENCE.md:350`,
  `docs/commands/infra.md:63`, `docs/commands/roadmap.md:804`).
- Census probe:
  `uv run python -c "import re;from pathlib import Path;from markdown_it import MarkdownIt;from devops_cli.docs.vue_pages import _discover_markdown_files as d;p=MarkdownIt('gfm-like',{'html':True});F=list(d(Path('.')));B=[(r,t.map[0]+1,t.content.splitlines()[0]) for r in F for t in p.parse(Path(r).read_text()) if t.type=='html_block'];I=[(r,c.content) for r in F for t in p.parse(Path(r).read_text()) if t.type=='inline' for c in (t.children or []) if c.type=='html_inline'];T=re.compile(r'^</?[A-Za-z]');print(len(F),len([x for x in B if T.match(x[2])]),len([x for x in B if not T.match(x[2])]),len([x for x in I if T.match(x[1])]),len([x for x in I if not T.match(x[1])]))"`
  prints `179 0 10 3 0`: 179 pages, 0 block tags, 10 block comments, 3 inline tags and 0 other
  HTML tokens.
- `uv run devops docs site build --renderer vue --strict` on this repository exits 0 and writes
  the 2 markers `&lt;!-- GENERATED_INDEX_START --&gt;` and `&lt;!-- GENERATED_INDEX_END --&gt;`
  into `docs/index.html`.
- `uv run rumdl check --no-config --enable MD033 --output-format json` over the same pages gives
  2 findings (`docs/CLI_REFERENCE.md:350`, `docs/commands/infra.md:63`).

## Goals / Non-Goals

**Goals:**

- Fail the Vue site build in strict mode on each raw HTML tag of a published page, naming the
  page and the line.
- Warn for each raw HTML tag in the same build without `--strict`, and still build the site.
- Make the 3 raw HTML tags of the generated pages of devops-cli escaped placeholders, so the
  strict Vue build of this repository passes.
- State the rule for raw HTML in the site-build documents.

**Non-Goals:**

- Change the Vue renderer, its output or its `html: False` setting.
- Report HTML comments, processing instructions, declarations or CDATA. They are not tags; the
  census shows 0 of the last three in the published pages, and the 10 comments are markers of the
  docs generator and the synced-block tools (see D5).
- Add a dependency, change a manifest, or change the shared Pages workflow in
  `dan-petty/github-workflows`.
- Change the Zensical renderer or its defects.

## Decisions

### D1. Find the tags with the tokenizer of `markdown_it` and `html: True`

Add `_raw_html_tags(pages_dir: Path, md_files: Sequence[str]) -> list[RawHtmlTag]` to
`src/devops_cli/docs/vue_pages.py`. It creates
`MarkdownIt("gfm-like", {"html": True, "linkify": False, "typographer": False})` (the preset and
options of `:631`, with `html: True`) and parses the text of each staged page. It reports:

- an `html_block` token at `token.map[0] + 1`, with `tag` the first line of `token.content`
  stripped, when `_TAG_START_RE = re.compile(r"^</?[A-Za-z]")` matches that line;
- an `html_inline` child of an `inline` token, when the same pattern matches `child.content`. To
  locate its line accurately without drifting on Markdown delimiters (`**`, `` ` ``, `[text](url)`)
  or flattened newlines in `code_inline`, search the raw source lines `lines[token.map[0]:token.map[1]]`
  in order for the next unescaped occurrence of `child.content` (skipping matches preceded by an
  odd number of backslashes and spans inside backtick code spans), advancing a `(line_offset, col)`
  cursor per `html_inline` child so duplicate tags on separate lines report their own line numbers.

The tokenizer of the same library that renders the page is the definition of what `html: False`
escapes. Code spans and code blocks give `code_inline`, `fence` and `code_block` tokens, so a tag
inside code gives no finding. Autolinks such as `<https://example.com>` and `<user@example.com>`
are link tokens, not HTML tokens. The `tag` text is the source text of the tag, for example
`<div class="cards">`.

Sample source: `uv run python -c "from markdown_it import MarkdownIt; print([(t.type, t.map, t.content) for t in MarkdownIt('gfm-like', {'html': True}).parse('# T\n\n<div class=\"a\">\nx\n</div>\n')])"` prints `[('heading_open', [0, 1], ''), ('inline', [0, 1], 'T'), ('heading_close', None, ''), ('html_block', [2, 5], '<div class="a">\nx\n</div>\n')]`. The first test of group 1 of the tasks uses that page: the `<div class="a">` block is on line 3 and the `html_block` token holds the whole block in one token.

The inline line calculation has its own probe:
`uv run python -c "from markdown_it import MarkdownIt; t=MarkdownIt('gfm-like', {'html': True}).parse('line one\nline two <span>x</span>\n')[1]; print(t.type, t.map, [(c.type, c.content) for c in t.children])"`
prints `inline [0, 2] [('text', 'line one'), ('softbreak', ''), ('text', 'line two '), ('html_inline', '<span>'), ('text', 'x'), ('html_inline', '</span>')]`, so the `<span>` on the second line of the paragraph gives line 2.

The tokenizer over a page with two `<div>` blocks separated by a blank line gives two `html_block`
tokens, one for each block. Two contiguous `<div>` blocks with no blank line between them give one
`html_block` token (CommonMark HTML block rule), so one finding at its opening line. An inline pair
such as `<b>x</b>` gives two `html_inline` children, so two findings, one for the opening tag and
one for the closing tag.

### D2. Run the check on the staged pages and fail strict before the render

Call `_raw_html_tags(pages_dir, md_files)` in `build_vue_docs_site()` after the link rewrite
(`vue_pages.py:695-703`) and before `_render_markdown_pages()` (`:705`). `_rewrite_page()`
(`src/devops_cli/docs/site.py:422-437`) replaces link destinations in place and adds no line, so
the line numbers are those of the repository file.

When `strict` is true and the list is not empty, raise `DocsSiteError` before the build writes a
file:

```
findings = ", ".join(f"{item.page}:{item.line}" for item in raw_html)
raise DocsSiteError(
    MESSAGES.docs.site_raw_html_defects.format(findings=findings),
    details={"raw_html": [item.model_dump() for item in raw_html]},
)
```

Otherwise the build continues, and the findings go into the `SiteDefects` of the report:
`SiteDefects(outside_nav=outside_nav, without_build_commit=[], raw_html=raw_html)`. The existing
strict check for `outside_nav` stays as it is.

### D3. The report shape and the messages

Add a frozen model beside `SiteDefects` in `src/devops_cli/docs/site.py`:

```
class RawHtmlTag(BaseModel):
    """A raw HTML tag that the Vue renderer shows as text."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    page: str
    line: int
    tag: str
```

and `raw_html: list[RawHtmlTag] = Field(default_factory=list)` to `SiteDefects` (import `Field`
from pydantic). The two existing constructors (`src/devops_cli/docs/site.py:274` and
`tests/docs/test_site.py:233,251`) name the two old fields only and keep passing.

Add two messages beside `site_outside_nav` in `src/devops_cli/lang/en/messages.py:1502-1503`:

```
site_raw_html: str = (
    "The page {page} holds the raw HTML tag {tag} at line {line}. "
    "The Vue renderer shows it as text."
)
site_raw_html_defects: str = (
    "The Vue docs site holds raw HTML tags that the renderer shows as text: {findings}."
)
```

In `src/devops_cli/commands/docs.py` after the two defect loops (`:254-257`), print one warning
for each finding:

```
for finding in report.defects.raw_html:
    print_warning(
        MESSAGES.docs.site_raw_html.format(
            page=finding.page, line=finding.line, tag=finding.tag
        )
    )
```

The strict error of D2 names each finding as `page:line`, for example `docs/guide.md:3`. The
warning names the page, the line and the tag. `print_warning` is the function that the two
existing defect warnings use, and `tests/commands/test_docs_site.py:97-120` shows that the CLI
captures it in the output.

### D4. Escape a placeholder that holds a space in the docs generator

`_escape_angle_brackets()` (`src/devops_cli/docs/generator.py:238-252`) escapes each placeholder
that `_PLACEHOLDER_TAG_RE` (`:102`) matches, except a standard HTML tag of
`CONST_STANDARD_HTML_TAGS` (`src/devops_cli/config/constants.py:1672`). The pattern
`r"<([a-zA-Z][a-zA-Z0-9_-]*)>"` holds no space, so the placeholders `<data dir>` (from
`src/devops_cli/lang/en/help.py:908`) and `<window id>` (from `:2556`) pass unescaped into the
generated pages.

Widen the pattern to `r"<([a-zA-Z][^<>\n]*)>"`. `_replace_tag` then gives `<data dir>` the tag
text `data dir`, which is not in `CONST_STANDARD_HTML_TAGS`, and escapes it to `\<data dir\>`;
`<details>` and `<summary>` stay, as the test at `tests/docs/test_docs.py:417-419` requires.
`uv run devops docs generate` rewrites the 3 lines above plus the 9 `<repos.base_dir>` lines in
`docs/commands/infra.md` (`:27,54,83,109,137,172,195,219,243`, from
`src/devops_cli/lang/en/help.py:873`), 12 lines total. No other published page changes.

### D5. Scope: raw HTML tags, not comments or other HTML

The issue names `<div>` blocks and its acceptance criteria count blocks; the docs rule says a
page holds no raw HTML tag. The check reports the tags that `_TAG_START_RE` matches and leaves
out the HTML comments, processing instructions, declarations and CDATA that CommonMark also
escapes.

The 10 HTML comment blocks in the 4 published pages are the markers that the docs generator and
the synced-block tools find and replace (`docs/index.md:34,93`, `CONTRIBUTING.md:50,63`,
`docs/adr/README.md:176,260`, `docs/roadmap/job-success.md:9,47,93,110`; the tools are tested at
`tests/docs/test_docs.py:1030` and `tests/docs/test_docs_job_result_bounds.py:40-63`). A check
that failed on them would fail the strict Vue build of this repository until those tools change
their markers, which is a different change. The tasks name this as a follow-up issue.

### D6. State the rule in the site-build documents

- `src/devops_cli/lang/en/help.py:1290-1293` `site_strict` adds: "With the Vue renderer, also
  fail on a raw HTML tag in a page, which the renderer shows as text." `uv run devops docs
  generate` writes the text into the `--strict` row of `docs/commands/docs.md:64`.
- `docs/SDLC.md`, the docs site build section, after the `--strict` paragraph at line 264, adds a
  paragraph: a page of `docs/` holds no raw HTML tag; the Vue renderer sets `html: False` and
  shows each raw HTML tag as text, where Zensical and GitHub render it; with
  `devops docs site build --renderer vue --strict` a raw HTML tag fails the build and the error
  names the page and the line; without `--strict` the build prints one warning for each tag.
- The `Pages` paragraph at `docs/SDLC.md:266` is wrong (it says the workflow builds the Zensical
  site) and #10976 (open) owns its correction. This change does not edit it.

## Rejected alternatives

- **PyMarkdown MD033** (alternatives block of #10979, verdict `partly`): rejected because
  `pyproject.toml` and `uv.lock` hold no PyMarkdown package, so the change would add a second
  Markdown linter beside rumdl 0.4.3 (`pyproject.toml:113`) with a lock update and a dependency
  audit, and MD033 reports HTML elements, not the set that `markdown_it` with `html: False`
  escapes.
- **rumdl 0.4.3 MD033** (already a dependency at `pyproject.toml:113`, called at
  `src/devops_cli/roadmap/steps/docs_audit.py:397`): rejected because the probe over the 179
  published pages found 2 findings against 13 raw HTML tokens from `markdown_it`; it missed
  `<window id>` and the 10 HTML comment blocks, and it reports only element names, so a page with
  `<my-widget>` would pass the check and still show the tag as text.
- **Strip or render raw HTML in the Vue renderer instead of a check**: rejected because the issue
  asks for a check that fails in strict mode and warns otherwise; a renderer change hides the
  difference from the Zensical build and GitHub, and the docs rule would have nothing to enforce.
- **Include HTML comments in the check**: rejected for this change because the 10 markers in 4
  pages belong to the docs generator and the synced-block tools; a follow-up issue tracks them.
- **Fail the build on a warning without `--strict`**: rejected because acceptance criterion 2
  requires the non-strict build to exit 0 and print the warnings.

## Risks / Trade-offs

- **An inline pair gives two findings.** `<b>x</b>` reports the opening and the closing tag; a
  reader sees two warnings for one pair. Mitigation: each finding names its line and tag, and the
  requirement counts raw HTML tags.
- **A `<div>` block with a blank line inside gives one finding for each escaped fragment.**
  CommonMark ends an HTML block at a blank line, so the opening `<div>` and the closing `</div>`
  of a card with blank lines are two `html_block` tokens. Mitigation: each finding names its
  line, as the issue's evidence counts escaped `<div` lines.
- **The shared Pages workflow may not pass `--strict`.** Its command lives in
  `dan-petty/github-workflows` (`pages.yml:36`); without `--strict` the build warns and still
  publishes. Mitigation: the docs state the rule and the strict mode; changing the shared
  workflow is outside this repository.
- **The generator change widens which text is escaped.** A generated docstring that holds
  `<two words>` or `<repos.base_dir>` in prose now shows `\<two words\>` instead of a tag. That
  rewrites the 3 lines of D1 plus the 9 `<repos.base_dir>` lines in `docs/commands/infra.md`
  (12 lines total); no other published page changes.

## Migration Plan

1. Merge the change. The strict Vue build of devops-cli passes after the generator change; the
   Zensical build and the generated docs change at the 3 lines only.
2. Rollback is a revert of the commit; the Vue build returns to no raw HTML check and the
   generated docs keep the 3 tags.

## Open Questions

- Should the shared Pages workflow run `uv run devops docs site build --renderer vue --strict`?
  The workflow is in another repository, and this change does not touch it.
- Should a later change report HTML comments and other non-tag HTML (the 10 markers in 4 pages)?
  The check and the docs rule would then cover them too.
