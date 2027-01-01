# Tasks

## 1. The heading id follows the GitHub rule

Kind: behavior.

- [ ] 1.1 Add three failing tests to `tests/docs/test_vue_pages.py`. Each test makes its own small repository in `tmp_path`, stubs git with `_stub_git(process_fake)` so that the `origin` is `https://github.com/example/demo.git`, and calls `build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)`. `test_heading_id_keeps_a_variation_selector` writes `README.md` with `## ⚙️ Installation` and `[i](#%EF%B8%8F-installation)` and asserts that the build returns and that the built home page holds the heading id `\ufe0f-installation`. `test_heading_id_keeps_the_hyphen_of_a_terminal_image` writes `README.md` with `## Lib ![b](https://example.com/b.svg)` and `[i](#lib-)` and `docs/plain.md` with `## Lib`, and asserts that the build returns and that the ids are `lib-` and `lib`. `test_heading_id_of_devanagari_keeps_combining_marks` writes a page with `## हिन्दी` and asserts that the heading id is `हिन्दी`, which holds the combining marks of the heading text.
  Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py`
- [ ] 1.2 In `src/devops_cli/docs/vue_pages.py`, delete `_SLUG_STRIP_RE` and `_SLUG_SPACE_RE` and rewrite `_slugify(text)`: import `unicodedata`, lower-case the text, drop each character whose `unicodedata.category()` is `No`, `Pd` except `-`, `Pe`, `Pf`, `Pi`, `Po`, `Ps`, `S` with any second letter, `Cc`, `Cf`, `Cn`, `Co` or `Z` other than the space, replace each space with `-`, keep every other character, and return `section` when no character is left. In `_inject_heading_ids`, keep `.strip()` for `first_h1` and give `_slugify` the plain text of the heading without a trim.
  Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py`

## 2. The anchor check reads the address that Markdown gives the link

Kind: behavior.

- [ ] 2.1 Add the failing test `test_strict_build_accepts_an_escaped_character_in_a_heading_link` to `tests/docs/test_vue_pages.py`. It makes its own repository in `tmp_path` with `_stub_git(process_fake)`, with the published page `docs/start.md` that holds `[i](guide.md#my\_heading)` and the published page `docs/guide.md` that holds `## My_heading`, and asserts that `build_vue_docs_site(..., strict=True, ...)` returns and that `report.defects.missing_anchors == []`.
  Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py`
- [ ] 2.2 In `src/devops_cli/docs/vue_pages.py`, add a helper that reads one destination as the site parser reads a link: it parses `[x](<destination>)` with `_markdown(repo_root)`, returns the `href` of the `link_open` token, and returns the destination as it stands when the parse gives no link. In `_missing_anchor`, keep the finding with `link=destination` as the source holds it, and when `unquote(parts.fragment)` is not a heading id of the target page, compare the anchor of the address that the helper gives the destination before the finding is returned. Pass `repo_root` from `_missing_anchors`, and through the call of `_missing_anchors` in `build_vue_docs_site`.
  Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py`

## 3. The path of each rewritten internal link is percent-encoded

Kind: behavior.

- [ ] 3.1 Add the failing test `test_built_hrefs_of_a_folder_with_a_hash_keep_the_encoded_segment` to `tests/docs/test_vue_pages.py`. It makes its own repository in `tmp_path` with `_stub_git(process_fake)`, with `README.md` that holds `[x](docs/c%23/)`, with the published page `docs/start.md` that holds `[y](c%23/README.md)`, and with the published page `docs/c#/README.md`, then asserts that the strict build returns, that the built home page holds `href="docs/c%23/"`, and that the built page of `docs/start.md` holds `href="../../docs/c%23/"`. In the existing test of the document name with a quote character, change the two expected addresses at `tests/docs/test_vue_pages.py:1245` and `:1248` to `docs/x%22%20onclick%3D%22alert%281%29/`.
  Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py`
- [ ] 3.2 In `_address_links` of `src/devops_cli/docs/vue_pages.py`, set `attrs["href"]` to `quote(rel)` plus the fragment, as `_address_images` writes the address of an image and as `quote` is already imported at `src/devops_cli/docs/vue_pages.py:19`.
  Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py`

## 4. The strict build of this repository

Kind: other.

- [ ] 4.1 Run the strict Vue build of the documents of this repository, as the issue asks, and fix a finding if it reports one.
  Verification: `$ uv run devops docs site build --renderer vue --strict`

## 5. Documents

Kind: other.

- [ ] 5.1 In `docs/SDLC.md`, in the paragraph of the Vue renderer that gives each heading the id of GitHub (`docs/SDLC.md:236`), state that the id keeps combining marks and that no text is trimmed, and add that the build writes the path of each internal link that it rewrites as a percent-encoded URL path.
  Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12299-accept-each-heading-link-that-github` after every task is ticked and the checks pass.
- Pending an agent: after the merge, on `origin/main`, run `uv run devops docs site build --renderer vue --strict` and post one comment on #12299 that holds the line `<!-- devops-roadmap-agent-result -->` and says whether the command exits 0 and what it prints.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
