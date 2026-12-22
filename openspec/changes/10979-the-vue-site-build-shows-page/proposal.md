# Proposal

## Why

`devops docs site build --renderer vue` creates its Markdown renderer with `html: False`
(`src/devops_cli/docs/vue_pages.py:631`), so the Vue site shows each raw HTML tag of a page as
text, where the Zensical build and GitHub render it. Pull request #10966 (closed as merged) put
index cards (`<div>` blocks) into `docs/index.md`; the Zensical build and its layout check passed,
and a Vue build of the same commit wrote 15 lines with an escaped `<div` into `docs/index.html`
(#10979). The shared Pages workflow publishes the Vue build, so the fault would have been live
after the merge, and no check failed.

## What Changes

- `build_vue_docs_site()` finds each raw HTML tag in a published page with the tokenizer of
  `markdown_it` with `html: True`, and keeps the page path, the line and the tag. With `--strict`,
  the build raises `DocsSiteError` that names the page and the line of each tag before it writes
  the site. Without `--strict`, the build writes the site and `devops docs site build` prints one
  warning for each tag, with its page and line.
- A tag in a code span or a fenced code block is no raw HTML tag of the page: the tokenizer gives
  it no `html_block` or `html_inline` token.
- `SiteDefects` in `src/devops_cli/docs/site.py` holds the findings (`raw_html`), so the command
  reports them with the existing defects of a built site. Two messages in
  `src/devops_cli/lang/en/messages.py` hold the warning and the strict error text.
- `_escape_angle_brackets()` in `src/devops_cli/docs/generator.py` escapes a placeholder that
  holds a space or dot, such as `<data dir>`, `<window id>`, and `<repos.base_dir>`. The 3 raw
  HTML tags of the generated pages of devops-cli (`docs/CLI_REFERENCE.md:350`,
  `docs/commands/infra.md:63`, `docs/commands/roadmap.md:804`) plus the 9 `<repos.base_dir>`
  occurrences in `docs/commands/infra.md` (`:27,54,83,109,137,172,195,219,243`, from
  `src/devops_cli/lang/en/help.py:873`) become escaped placeholders (12 lines total), and the
  strict Vue build of devops-cli passes.
- The `--strict` help text in `src/devops_cli/lang/en/help.py` and the docs site build section of
  `docs/SDLC.md` state the rule: a page holds no raw HTML tag. `devops docs generate` writes the
  help text into `docs/commands/docs.md`.

The change alters the exit code and the output of a command, so it carries a spec delta for
`docs-site`. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: five ADDED requirements. The strict Vue build fails on a raw HTML tag in a page;
  without `--strict` the build warns for each tag; a tag in code is no finding; a page with no raw
  HTML tag passes the strict build; the site-build docs state the rule.

## Impact

- `src/devops_cli/docs/vue_pages.py`, `src/devops_cli/docs/site.py`,
  `src/devops_cli/docs/generator.py`, `src/devops_cli/commands/docs.py`,
  `src/devops_cli/lang/en/messages.py`, `src/devops_cli/lang/en/help.py`.
- `tests/docs/test_vue_pages.py`, `tests/commands/test_docs_site.py`, `tests/docs/test_docs.py`.
- `docs/commands/docs.md`, `docs/CLI_REFERENCE.md`, `docs/commands/infra.md`,
  `docs/commands/roadmap.md` (generated) and `docs/SDLC.md`.
- No dependency change: the check uses `markdown_it` (a transitive dependency resolved in
  `uv.lock:2143` via `textual`/`rich`, listed under `[tool.deptry.per_rule_ignores] DEP003` at
  `pyproject.toml:477`).

## Feasibility

**Premise verdict:** holds

Confirmed in this checkout (`b5fc7aad8`, Python 3.15.3, markdown_it 4.3.0, rumdl 0.4.3) on
2026-12-22:

- `src/devops_cli/docs/vue_pages.py:631` creates
  `MarkdownIt("gfm-like", {"html": False, "linkify": False, "typographer": False})`. A probe with
  that parser renders `<div>\nx\n</div>` as `<p>&lt;div&gt;\nx\n&lt;/div&gt;</p>`, and renders
  `<!-- a comment -->` as `<p>&lt;!-- a comment --&gt;</p>`.
- A probe repository with `docs/guide.md` that holds a `<div class="cards">` block:
  `uv run devops docs site build --renderer vue --strict --root .data/agent/scratch/probe-repo -o .data/agent/scratch/probe-site`
  exited 0 on this checkout and wrote `&lt;div class=&quot;cards&quot;&gt;` at line 44 of
  `docs/guide/index.html`.
- `uv run devops docs site build --renderer vue --strict -o .data/agent/scratch/vue-strict` on
  this repository exited 0 today and wrote the 2 markers `&lt;!-- GENERATED_INDEX_START --&gt;`
  and `&lt;!-- GENERATED_INDEX_END --&gt;` into `docs/index.html`.
- The tokenizer of `markdown_it` with `html: True` over the 179 published pages of this
  repository gives 13 raw HTML tokens: 10 HTML comment blocks in 4 pages, and 3 inline tags
  (`<data dir>` at `docs/CLI_REFERENCE.md:350` and `docs/commands/infra.md:63`, `<window id>` at
  `docs/commands/roadmap.md:804`).
- The 3 tags come from `src/devops_cli/lang/en/help.py:908` and `:2556` through
  `_escape_angle_brackets()` (`src/devops_cli/docs/generator.py:238-252`), whose
  `_PLACEHOLDER_TAG_RE` at `:102` matches only `<tag>` with no space. The probe
  `_clean_text("stay in <data dir>/infra/<owner>/")` returns
  `stay in <data dir>/infra/\<owner\>/`.
- #10966 is closed as merged (`b29df26ee`). #10976 is open and corrects the `Pages` paragraph of
  `docs/SDLC.md`; this change touches the `--strict` paragraph above it and leaves the `Pages`
  paragraph as it is.

Not confirmed: the command that the shared Pages workflow runs. The workflow is in
`dan-petty/github-workflows` (`pages.yml:36`), outside this repository, so this checkout shows
only the call (`deploy: true`).

## Existing Tool Considered

The alternatives block of #10979 records verdict `partly` for PyMarkdown (MIT, maintained): its
MD033 rule finds multi-line HTML blocks with file and line and has `allowed_elements`, but it has
no warning severity, no view of the renderer, and is a standalone linter. `pyproject.toml` and
`uv.lock` hold no PyMarkdown package. The repository already carries rumdl 0.4.3
(`pyproject.toml:113`), whose MD033 rule `src/devops_cli/roadmap/steps/docs_audit.py:397` calls at
runtime. A probe of
`uv run rumdl check --no-config --enable MD033 --output-format json` over the 179 published pages
of this repository found 2 findings (`docs/CLI_REFERENCE.md:350` and `docs/commands/infra.md:63`);
it missed the inline `<window id>` and the 10 HTML comment blocks, because MD033 reports only HTML
elements. Neither tool reports the set that `markdown_it` escapes.

The open library that covers the need is `markdown_it` (MIT, maintained; transitive dependency in
`uv.lock:2143`, DEP003-ignored at `pyproject.toml:477`), the renderer's own parser: `MarkdownIt("gfm-like", {"html": True})` gives
an `html_block` token with `map` for each block and an `html_inline` child for each inline tag,
which is the exact set that `html: False` escapes. The change uses that tokenizer and adds no
dependency. Cost to build, keep and fix the walk over the tokens: about 30 lines and 4 tests,
about 30 minutes, against a new dependency, a `uv.lock` update, a dependency audit and a mapping
from a linter's output to the renderer. Internal code deleted: none; `_PLACEHOLDER_TAG_RE` at
`src/devops_cli/docs/generator.py:102` widens its pattern.

## Dependencies

None.
