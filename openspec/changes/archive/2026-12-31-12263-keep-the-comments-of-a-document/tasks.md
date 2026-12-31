# Tasks

## 1. Comments give no text on the page

- [x] 1.1 Add `tests/docs/test_vue_site_comments.py` with these two tests. `test_a_page_shows_no_text_of_an_html_comment`
  builds a temporary repository that holds `docs/guide.md` (`# Guide`, the line
  `<!-- GENERATED_INDEX_START -->`, a comment of three lines with an empty line and
  `![hidden](pic.png)` in it, and `After <!-- inline note --> end` in a line), with `strict=True`; it
  asserts that the page `docs/guide/index.html` holds `After` and `end` and no `GENERATED_INDEX_START`,
  no `hidden`, no `inline note` and no `pic.png`, and that the `excerpt` of `search-index.json` holds
  no part of either comment. `test_a_comment_inside_code_stays_on_the_page` builds a page with
  `` `<!-- keep -->` `` in a code span and in a fenced code block and asserts the two
  `&lt;!-- keep --&gt;` texts in its `<code>` elements. Stub the git calls of the build as the other
  tests of `tests/docs/` do. The tests fail today, because the renderer writes the comment text as
  paragraphs.
  Verification: `$ uv run pytest -n 4 tests/docs/test_vue_site_comments.py`
- [x] 1.2 In `_render_markdown_pages` (`src/devops_cli/docs/vue_pages.py:840`) build the parser with
  `"html": True` and install two render rules, for `html_block` and for `html_inline`. Each rule takes
  the `content` of the token, removes each `<!--` with the text up to and including its `-->` (a `<!--`
  with no `-->` stays), gives `""` when no text remains, and otherwise escapes the remaining text: a
  `<p>` with the stripped text for an `html_block`, the escaped text for an `html_inline`. The docstring
  of `_raw_html_tags` (line 810) states the new rule: the renderer reads raw HTML with the same parser
  options as the check, except that its two render rules escape each tag that is no comment.
- [x] 1.3 Add `test_a_raw_html_tag_of_a_non_strict_page_stays_escaped_text` to
  `tests/docs/test_vue_site_comments.py`: a page of `docs/` holds `<script>alert(1)</script>` and the
  build runs with `strict=False`; the test asserts that the page HTML holds
  `&lt;script&gt;alert(1)&lt;/script&gt;` and no `<script>alert(1)</script>`. The test fails when a
  render rule gives the raw content of a token, which makes the block a script element of the site.
  Verification: `$ uv run pytest -n 4 tests/docs/test_vue_site_comments.py`

## 2. The home page renders the first page from the site root

- [x] 2.1 Add `tests/docs/test_vue_site_home.py` with two tests that fail today. Each builds a temporary
  repository with no `README.md` and no `index.md`, and stubs the git calls so the build has no address
  of the repository. `test_the_home_page_links_from_the_site_root` writes `docs/guide/a.md` with
  `[b](b.md)` and `docs/guide/b.md`, and asserts that the address of that link in `index.html` resolves
  from the root of the site to `docs/guide/b/index.html` and that no `href` of the article of `index.html`
  starts with `../`. `test_the_home_page_shows_a_relative_picture_from_the_site_root` also writes
  `docs/guide/pic.png` and `![p](pic.png)` in `docs/guide/a.md`, and asserts that the `src` of that
  picture in `index.html` resolves from the root of the site to `docs/guide/pic.png` and that the `src`
  in `docs/guide/a/index.html` resolves to the same file. Both tests join the address with the directory
  of the page to resolve it, so the form of a correct address is free.
  Verification: `$ uv run pytest -n 4 tests/docs/test_vue_site_home.py`
- [x] 2.2 Render the article of one page in a function that takes the page text of the staged pages, the
  path of the page, the page key and the map of the pages, and call it from `_render_markdown_pages`
  for each page with the key of that page (`src/devops_cli/docs/vue_pages.py:840`). In
  `build_vue_docs_site` call the same function once more for the first page with the empty page key when
  no page holds the empty key, and give the result to `_write_site_outputs`, which writes it into
  `index.html` in place of the copy of the body and the excerpt of the first page (lines 708 to 728).
  Keep the title, the section and the excerpt of that home page as they are. `test_the_home_page_links_from_the_site_root`
  passes.
  Verification: `$ uv run pytest -n 4 tests/docs/test_vue_site_home.py`
- [x] 2.3 Extend `_rewrite_internal_md_links` (`src/devops_cli/docs/vue_pages.py:290`) to take the
  repository root and to rewrite a relative `src` of the body as well: when the path that the page
  directory and the address give is a file of the repository, the address becomes
  `_relative_href(page_key, path)`. Leave an address with a scheme, a host or a leading `/` as it is.
  `test_the_home_page_shows_a_relative_picture_from_the_site_root` passes, and the page
  `docs/guide/a/index.html` keeps a picture address that resolves to `docs/guide/pic.png`.
  Verification: `$ uv run pytest -n 4 tests/docs/test_vue_site_home.py`
- [x] 2.4 Run the tests of the Vue site to confirm that no other page changed its addresses or its text.
  Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py tests/docs/test_vue_site_icon.py tests/docs/test_vue_site_layout.py tests/docs/test_site.py tests/docs/test_site_unpublished.py`

## 3. The document of the site build

- [x] 3.1 In `docs/SDLC.md`, replace the sentence `The Vue renderer sets html: False and shows each raw HTML
  tag as text, where Zensical and GitHub render it.` with a sentence that states the rule the renderer
  now holds: the Vue renderer escapes each raw HTML tag and shows it as text, where Zensical and GitHub
  render it, and it gives no text for an HTML comment, in the page and in the search index. Keep the
  rest of the paragraph.
  Verification: `$ uv run pre-commit run rumdl-check --all-files`

## Workflow follow-up

- Pending an agent: post one comment on the item with the exit status of `uv run devops docs site build --renderer vue --strict -o .data/agent/site-12263 && grep -rl -e GENERATED_INDEX_START -e ADR_INDEX_START .data/agent/site-12263 | wc -l`, which must be 0, where 2 files hold a marker today.
- Pending an agent: post one comment on the item with the exit status of `uv run pytest -n 4 tests/docs/test_vue_site_home.py`, which must be 0.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
