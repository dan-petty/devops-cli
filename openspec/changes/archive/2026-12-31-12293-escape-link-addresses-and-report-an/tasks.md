# Tasks

## 1. Escape each rewritten link address of the Vue site

Kind: behavior.

- [x] 1.1 Add a failing test in `tests/docs/test_vue_pages.py` that builds the Vue site of a repository whose `README.md` holds `[x](docs/x%22%20onclick=%22alert%281%29.md)` and whose published file `docs/x" onclick="alert(1).md` holds a paragraph. Parse the built home page with `html.parser` and assert one `href` attribute on that link with the value `docs/x&quot; onclick=&quot;alert(1)/` unescaped to `docs/x" onclick="alert(1)/`, and no `onclick` attribute. Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py`
- [x] 1.2 Add `_address_links` in `src/devops_cli/docs/vue_pages.py`: for each `link_open` child token of a page, read the `href`, skip a link with a scheme, a host, no path or a path that starts with `/`, skip a link whose destination `_split_destination` of task 2.2 rejects, and skip a link that `_link_target_md` does not resolve to a published page. Set `attrs["href"]` to `_relative_href(page_key, md_to_key[target])` plus the fragment. Call it in `_render_page_article` before `renderer.renderer.render`, beside `_address_images`. Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py`
- [x] 1.3 Delete `_MD_LINK_RE` and `_rewrite_internal_md_links` and the call of `_rewrite_internal_md_links` in `_render_page_article`. Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py`

## 2. Report a link with an invalid host

Kind: behavior.

- [x] 2.1 Add the failing tests. In `tests/docs/test_vue_pages.py`, build the Vue site of a repository whose `README.md` holds `[x](http://[foo:bar]/x.md)` twice, and assert that the build returns, that the built page keeps the destination `http://[foo:bar]/x.md`, and that `report.defects.malformed_links` holds one finding with the page `README.md` and the link `http://[foo:bar]/x.md`. In `tests/docs/test_site.py`, assert the same two facts through `stage_site` and `staged.malformed_links`, and that `build_site` reports the finding of the stage. Verification: `$ uv run pytest -n 4 tests/docs/test_site.py tests/docs/test_vue_pages.py`
- [x] 2.2 Add `_split_destination(destination: str) -> SplitResult | None` in `src/devops_cli/docs/site.py`. It calls `urlsplit` on the destination with its surrounding `<` and `>` removed and returns `None` when `urlsplit` raises `ValueError`. Use it at the five sites `_GitHubLinks.target`, `_names_an_image`, `_missing_anchor`, `_address_images` and `_address_links`. Verification: `$ uv run pytest -n 4 tests/docs/test_site.py tests/docs/test_vue_pages.py`
- [x] 2.3 Add the model `MalformedLink(page, link)` and the collector `_MalformedLinks` in `src/devops_cli/docs/site.py`, with one finding for each page and link. Add `malformed_links: list[MalformedLink]` to `SiteDefects` and to `StagedSite`. Pass the collector through `_GitHubLinks`, `_rewrite_page`, `_render_page_article` and `_missing_anchors`, put the findings of the stage into `StagedSite`, and copy them into the `defects` that `build_site` returns. Verification: `$ uv run pytest -n 4 tests/docs/test_site.py tests/docs/test_vue_pages.py`
- [x] 2.4 Add the message `site_malformed_link` to `src/devops_cli/lang/en/messages.py`, beside `site_missing_anchor`, which names the page and the link. Print one warning for each `report.defects.malformed_links` record in `devops docs site build` in `src/devops_cli/commands/docs.py`. Verification: `$ uv run pytest -n 4 tests/docs/test_site.py tests/docs/test_vue_pages.py`

## 3. Checks and generated documents

Kind: other.

- [x] 3.1 Regenerate the documents with the changed message. Verification: `$ uv run devops docs generate`
- [x] 3.2 Run the repository lint target over the changed files. Verification: `$ make lint`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12293-escape-link-addresses-and-report-an` after every task is ticked and the checks pass.
- Pending an agent: after the merge, on `origin/main`, run `uv run devops docs site build --strict` and post in one comment on #12293 that the build exits 0 and names no malformed link.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
