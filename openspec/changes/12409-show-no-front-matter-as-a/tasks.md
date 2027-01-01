# Tasks

## 1. The Vue page parser hides the front matter of a document

Kind: behavior. One pull request: the failing tests, the parser rule and the strict repository build.

- [ ] 1.1 Write `tests/docs/test_vue_site_front_matter.py` with the test
  `test_vue_site_shows_no_text_of_front_matter`, following `tests/docs/test_vue_site_comments.py`: the
  `_stub_git` helper and `write_files` (see `tests/support/docs_site.py`). The repository holds
  `docs/adr/0001-record.md` with the three front matter lines `---`, `status: superseded`, `---`, an
  empty line, `# Record title`, an empty line and the body text `The record body word.`, and
  `docs/guide.md` with `# Guide`, an empty line, `First`, an empty line, `---`, an empty line and
  `Second`. Call `build_vue_docs_site(repo, output_dir=tmp_path / "out", built_at=_BUILT_AT)` and
  assert that the `<article class="docs-site__prose">` of `out/docs/adr/0001-record/index.html`,
  stripped, starts with `<h1`, holds no `<hr` and holds neither `status` nor `superseded`, that its
  entry in `out/search-index.json` holds `The record body word.` and neither `status` nor
  `superseded`, and that the article of `out/docs/guide/index.html` holds `<hr` between `First` and
  `Second`. The test fails on `main`: today the article of the adr page opens with `<hr` and a
  heading of the metadata.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_site_front_matter.py::test_vue_site_shows_no_text_of_front_matter`
- [ ] 1.2 Add to the same file the test `test_vue_site_reports_no_tag_of_the_front_matter`. The
  repository holds `docs/adr/0001-record.md` whose lines are `---`, `title: "Use <b>bold</b> here"`,
  `---`, an empty line and `<b>body</b>` on line 5. Call
  `build_vue_docs_site(repo, output_dir=tmp_path / "out", built_at=_BUILT_AT)` and assert
  `report.defects is not None` and
  `[(item.page, item.line, item.tag) for item in report.defects.raw_html] == [("docs/adr/0001-record.md", 5, "<b>"), ("docs/adr/0001-record.md", 5, "</b>")]`.
  The test fails on `main`: today the two tags of the metadata line 2 are findings too.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_site_front_matter.py::test_vue_site_reports_no_tag_of_the_front_matter`
- [ ] 1.3 In `src/devops_cli/docs/vue_pages.py`, import
  `from mdit_py_plugins.front_matter import front_matter_plugin` in the third-party block after
  `from markdown_it.token import Token`, as `src/devops_cli/roadmap/adr.py:38` does, and call
  `.use(front_matter_plugin)` on the parser of `_markdown` before `_markdown` returns it. Do not
  strip the front matter from the page text and add no block or render rule for it: the plugin
  pushes a hidden `front_matter` token, so the renderer, the search excerpt and `_block_raw_html`
  already read it as metadata and each source line stays.
  Extend the docstring of `_markdown` with one sentence that states the front matter rule next to the
  picture-pair and comment rules.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_site_front_matter.py tests/docs/test_vue_pages.py tests/docs/test_vue_site_comments.py`
- [ ] 1.4 Run the strict Vue build over the documents of this repository and confirm the 84 documents
  with front matter build with no finding: the command exits 0 and prints a `✓ Built 184 pages` line.
  - Verification: `$ uv run devops docs site build --renderer vue --strict`

## Workflow follow-up

- Pending an agent: confirm the strict build of the repository documents passes after the merge and post the result in one comment on the item with the line `<!-- devops-roadmap-agent-result -->`: `uv run devops docs site build --renderer vue --strict` exits 0 and its output names `Built 184 pages`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
