# Tasks

## 1. Report the raw HTML tag that follows an HTML comment

Kind: behavior. Reads: `src/devops_cli/docs/vue_pages.py`, `tests/docs/test_vue_pages.py`. Changes: `src/devops_cli/docs/vue_pages.py`, `tests/docs/test_vue_pages.py`.

- [x] 1.1 Add the tests `test_vue_build_reports_the_first_tag_of_a_block_outside_its_comments` and `test_vue_build_reports_code_and_an_autolink_that_the_page_shows_as_written` to `tests/docs/test_vue_pages.py`. Each builds a page and compares the line and the tag of the findings.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py -k vue_build_reports` (fails before 1.2, passes after)
- [x] 1.2 In `src/devops_cli/docs/vue_pages.py`, add the pattern `_BLOCK_HTML_RE`. Change `_html_block_tag` to return the line offset and the text of the first tag outside the comments, and `_block_raw_html` to report the line with that offset. Keep one finding for each `html_block` token.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py`
  - Verification: `$ uv run ruff check src/devops_cli/docs/vue_pages.py tests/docs/test_vue_pages.py`
  - Verification: `$ uv run mypy src/devops_cli/docs/vue_pages.py`

## 2. Integration checks

Kind: other. Reads: `src/devops_cli/docs/vue_pages.py`. Changes: none.

- [x] 2.1 Build the Vue site of this checkout in strict mode, and confirm that the change adds no warning to the 184 published pages. The build prints `Built 184 pages` and exits 0.
  - Verification: `$ uv run devops docs site build --renderer vue --strict --output .data/agent/scratch/docs-site`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12296-report-a-raw-html-tag-after` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run devops docs site build --renderer vue --strict --output .data/agent/scratch/docs-site` and post in one comment on #12296 that the build exits 0 with `Built 184 pages` and prints no raw HTML warning.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
