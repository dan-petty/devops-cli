# Tasks

## 1. The Vue site build reports a raw HTML tag (behavior)

Kind: behavior. Reads: `src/devops_cli/docs/vue_pages.py`, `src/devops_cli/docs/site.py`, `src/devops_cli/commands/docs.py`, `src/devops_cli/lang/en/messages.py`, `tests/docs/test_vue_pages.py`, `tests/commands/test_docs_site.py`. Changes: `tests/docs/test_vue_pages.py`, `tests/commands/test_docs_site.py`, `src/devops_cli/docs/vue_pages.py`, `src/devops_cli/docs/site.py`, `src/devops_cli/commands/docs.py`, `src/devops_cli/lang/en/messages.py`, `docs/commands/docs.md`.

- [x] 1.1 Add the failing tests in `tests/docs/test_vue_pages.py`. `test_strict_vue_build_fails_on_a_div_block_and_names_the_page_and_line` writes `README.md` and `docs/guide.md` with `# Guide`, a blank line, `<div class="a">`, `card` and `</div>`, and asserts that `build_vue_docs_site(..., strict=True)` raises `DocsSiteError` whose message holds `docs/guide.md:3`. `test_vue_build_warns_for_each_div_block_without_strict` writes two `<div>` blocks separated by a blank line in `docs/guide.md` and invokes `devops docs site build --renderer vue` with `CliRunner`, as `test_cli_docs_site_build_renderer_vue` (`tests/docs/test_vue_pages.py:394`) does: it asserts exit code 0, the built `index.html`, and two warnings that name `docs/guide.md:3` and the line of the second block. `test_vue_build_reports_inline_html_tag_line_after_markdown_and_code_span` writes a multi-line paragraph holding a Markdown link, a multi-line `code_inline` span, a backslash-escaped `\<span>`, and a real `<span>` on a later line, and asserts the finding reports only the real `<span>` at its exact source line. `test_vue_build_excludes_html_comments_and_autolinks` writes `<!-- marker -->` and `<https://example.com>` and asserts `report.defects.raw_html == []`. `test_vue_strict_build_ignores_a_tag_in_code` writes `<div>` in a fenced code block and in backticks, and asserts that the strict build passes with `report.defects.raw_html == []`. `test_vue_strict_build_passes_clean_pages` asserts that a repository with no raw HTML tag builds with strict and no finding. In `tests/commands/test_docs_site.py`, `test_vue_strict_site_build_fails_on_a_raw_html_tag` calls `_answer_git(process_fake)`, passes `guide="# Guide\n\n<div>\ncard\n</div>\n"` to `write_site_repository`, and asserts that `cli("docs", "site", "build", "--renderer", "vue", "--strict", "--root", str(repo), "--output", str(out))` exits 1 and its output holds `docs/guide/page.md:3`. On the base, each test fails because the build reports no raw HTML.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py tests/commands/test_docs_site.py` (fails before 1.2 and passes after)
- [x] 1.2 Implement the check of design D1 to D3. In `src/devops_cli/docs/site.py`, add `RawHtmlTag` and `SiteDefects.raw_html` with `Field(default_factory=list)`. In `src/devops_cli/docs/vue_pages.py`, add `_raw_html_tags()` with the `MarkdownIt("gfm-like", {"html": True, "linkify": False, "typographer": False})` tokenizer and the `_TAG_START_RE` filter; call it after the link rewrite in `build_vue_docs_site()`; raise `DocsSiteError` with `MESSAGES.docs.site_raw_html_defects` when `strict` and the list is not empty; put the list into `SiteDefects` otherwise. Add `site_raw_html` and `site_raw_html_defects` to `src/devops_cli/lang/en/messages.py` beside `site_outside_nav`. In `src/devops_cli/commands/docs.py`, print one `print_warning` for each `report.defects.raw_html` after the two defect loops. Run `uv run devops docs generate` and commit what it writes.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py tests/commands/test_docs_site.py`
  - Verification: `$ uv run mypy --python-version 3.15 --strict src/devops_cli/docs/vue_pages.py src/devops_cli/docs/site.py src/devops_cli/commands/docs.py`
  - Verification: `$ uv run devops docs check`

## 2. The docs generator escapes a placeholder that holds a space (behavior)

Kind: behavior. Reads: `src/devops_cli/docs/generator.py`, `tests/docs/test_docs.py`, `src/devops_cli/lang/en/help.py`. Changes: `tests/docs/test_docs.py`, `src/devops_cli/docs/generator.py`, `docs/CLI_REFERENCE.md`, `docs/commands/infra.md`, `docs/commands/roadmap.md`.

- [x] 2.1 Add a failing test in `tests/docs/test_docs.py` beside `test_docs_cli_dry_run_and_format_helpers` at line 400: `_clean_text("stay in <data dir>/infra/<owner>/.")` equals `"stay in \\<data dir\\>/infra/\\<owner\\>/."`, and `_clean_text("project-review/<window id> under")` equals `"project-review/\\<window id\\> under"`. On the base, both keep the placeholder with a space unescaped.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs.py` (fails before 2.2 and passes after)
- [x] 2.2 Widen `_PLACEHOLDER_TAG_RE` at `src/devops_cli/docs/generator.py:102` to `re.compile(r"<([a-zA-Z][^<>\n]*)>")` as design D4 states, then run `uv run devops docs generate` and commit the 12 regenerated lines (`docs/CLI_REFERENCE.md:350`, `docs/commands/infra.md:63`, `docs/commands/roadmap.md:804`, plus the 9 `<repos.base_dir>` lines in `docs/commands/infra.md:27,54,83,109,137,172,195,219,243`). Run the strict Vue build of this repository and confirm that it exits 0 with no raw HTML warning.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs.py`
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
  - Verification: `$ uv run devops docs site build --renderer vue --strict -o .data/site-src/vue-check`

## 3. The site-build documents state the rule (documents)

Kind: documents. Reads: `src/devops_cli/lang/en/help.py`, `docs/SDLC.md`, `docs/commands/docs.md`. Changes: `src/devops_cli/lang/en/help.py`, `docs/commands/docs.md`, `docs/SDLC.md`.

- [x] 3.1 In `src/devops_cli/lang/en/help.py:1290-1293`, add to `site_strict` the sentence `With the Vue renderer, also fail on a raw HTML tag in a page, which the renderer shows as text.` Run `uv run devops docs generate` and commit the change to `docs/commands/docs.md:64`.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
- [x] 3.2 In `docs/SDLC.md`, after the `--strict` paragraph at line 264, add the rule of design D6: a page of `docs/` holds no raw HTML tag; the Vue renderer sets `html: False` and shows each raw HTML tag as text, where Zensical and GitHub render it; `devops docs site build --renderer vue --strict` fails on a raw HTML tag and names the page and the line; without `--strict` the build prints one warning for each tag. Leave the `Pages` paragraph at line 266 as it is (#10976, open, owns it).
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pre-commit run rumdl-check --files docs/SDLC.md docs/commands/docs.md`

## 4. Integration checks

Kind: other. Reads: the changed files. Changes: none.

- [x] 4.1 Run the tests of the Vue site build, the docs generator and the docs site command, the repository lint target, the strict OpenSpec validation and the strict Vue build of this repository.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py tests/docs/test_docs.py tests/commands/test_docs_site.py`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 10979-the-vue-site-build-shows-page --strict`
  - Verification: `$ uv run devops docs site build --renderer vue --strict -o .data/site-src/vue-check`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10979-the-vue-site-build-shows-page` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run devops docs site build --renderer vue --strict -o .data/site-src/vue-check` on `origin/main` and post in one comment on #10979 that the build exits 0 and prints no raw HTML warning.
- Follow-up issue to file: the 10 HTML comment markers in 4 published pages (`docs/index.md:34,93`, `CONTRIBUTING.md:50,63`, `docs/adr/README.md:176,260`, `docs/roadmap/job-success.md:9,47,93,110`) that the Vue renderer shows as text; this change covers raw HTML tags only.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
