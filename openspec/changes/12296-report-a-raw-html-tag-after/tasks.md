# Tasks

## 1. Report the raw HTML tag that follows an HTML comment

Kind: behavior. Reads: `src/devops_cli/docs/vue_pages.py`, `tests/docs/test_vue_pages.py`. Changes: `src/devops_cli/docs/vue_pages.py`, `tests/docs/test_vue_pages.py`.

- [ ] 1.1 Write the failing test first in `tests/docs/test_vue_pages.py`, after `test_vue_build_excludes_html_comments_and_autolinks`. Name it `test_vue_build_reports_a_tag_after_an_html_comment`. Follow the imports and the `_write_div_repository` and `_stub_git` helpers of that file. Use the document `"# Guide\n\n<!-- note --> <b>bold</b>\n\n<!-- only a comment -->\n"`, so line 3 holds an HTML comment and then a tag, and line 5 holds only an HTML comment. Call `build_vue_docs_site(repo, output_dir=tmp_path / "out", built_at=_BUILT_AT)` and assert that `report.defects is not None` and that `[(item.page, item.line, item.tag) for item in report.defects.raw_html] == [("docs/guide.md", 3, "<b>")]`. The equality asserts both cases at once: the tag after the comment gives one finding with the page, the line and the tag, and the comment alone gives no finding. On the base the test fails, because `_raw_html_tags` returns `[]` for that document.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py -k test_vue_build_reports_a_tag_after_an_html_comment` (fails before 1.2, passes after)
- [ ] 1.2 In `src/devops_cli/docs/vue_pages.py`, add near `_TAG_START_RE` (`vue_pages.py:71`) the two patterns `_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)` and `_RAW_TAG_RE = re.compile(r"</?[A-Za-z][^>]*>")`. Change `_html_block_tag` (`vue_pages.py:931`) to return a `tuple[int, str]`: replace each HTML comment of `token.content` with one newline for each newline of the comment, search the remaining text with `_RAW_TAG_RE`, and return `(text.count("\n", 0, match.start()), match.group(0))`, or `(0, "")` when no tag matches. Change `_block_raw_html` (`vue_pages.py:938`) to report the line `token.map[0] + 1 + offset`. Keep one finding for each `html_block` token, keep the inline path and the message `site_raw_html` unchanged, and change no other rule.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py`
  - Verification: `$ uv run ruff check src/devops_cli/docs/vue_pages.py tests/docs/test_vue_pages.py`
  - Verification: `$ uv run mypy src/devops_cli/docs/vue_pages.py`

## 2. Integration checks

Kind: other. Reads: `src/devops_cli/docs/vue_pages.py`. Changes: none.

- [ ] 2.1 Build the Vue site of this checkout in strict mode, and confirm that the change adds no warning to the 184 published pages. The build prints `Built 184 pages` and exits 0.
  - Verification: `$ uv run devops docs site build --renderer vue --strict --output .data/agent/scratch/docs-site`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12296-report-a-raw-html-tag-after` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run devops docs site build --renderer vue --strict --output .data/agent/scratch/docs-site` and post in one comment on #12296 that the build exits 0 with `Built 184 pages` and prints no raw HTML warning.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
