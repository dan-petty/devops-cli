# Tasks

## 1. GitHub heading ids of the Vue site (behavior)

Kind: behavior. Reads: `src/devops_cli/docs/vue_pages.py`, `tests/docs/test_vue_pages.py`. Changes: `tests/docs/test_vue_pages.py`, `src/devops_cli/docs/vue_pages.py`.

- [x] 1.1 Add a test to `tests/docs/test_vue_pages.py` that builds a page with a table of headings, including `Zero-trust security & egress safety principles`, `Response & remediation SLA`, `Port forwarding & automated configuration`, `⚠ BREAKING CHANGES` and `--strict`, and asserts each rendered heading id equals the GitHub id in the table: `zero-trust-security--egress-safety-principles`, `response--remediation-sla`, `port-forwarding--automated-configuration`, `-breaking-changes` and `--strict`.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py -k heading_ids`
- [x] 1.2 Change `_SLUG_SPACE_RE` in `src/devops_cli/docs/vue_pages.py` from a run of whitespace to one whitespace character and update its comment, so each whitespace character becomes one hyphen after `_SLUG_STRIP_RE` removes punctuation. Also remove `strip("-")` from `_slugify`, so a heading id keeps a hyphen at its start or its end.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py`

## 2. Strict heading-anchor check of the Vue site (behavior)

Kind: behavior. Reads: `src/devops_cli/docs/vue_pages.py`, `src/devops_cli/docs/site.py`, `src/devops_cli/commands/docs.py`, `src/devops_cli/lang/en/messages.py`, `tests/docs/test_vue_pages.py`, `tests/docs/test_site.py`, `tests/commands/test_docs_site.py`, `tests/support/docs_site.py`, `tests/support/paths.py`. Changes: `tests/docs/test_vue_pages.py`, `tests/commands/test_docs_site.py`, `src/devops_cli/docs/site.py`, `src/devops_cli/docs/vue_pages.py`, `src/devops_cli/commands/docs.py`, `src/devops_cli/lang/en/messages.py`.

- [x] 2.1 Add a test to `tests/docs/test_vue_pages.py` whose repository has `README.md` linking to an absent heading anchor `docs/guide.md#missing-heading`, run the strict Vue build, and assert `DocsSiteError` names `README.md` and the link. In the same test give `docs/guide.md` a heading with an ampersand and a link to its GitHub id, and assert that the link passes the strict build.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py -k missing_heading_anchor`
- [x] 2.2 Add a test to `tests/commands/test_docs_site.py` that invokes `devops docs site build --renderer vue` without `--strict` on a repository with a link to an absent heading anchor, and asserts exit code 0, a warning that names the source file and the link, and that the site is built.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_docs_site.py -k heading_anchor`
- [x] 2.3 Add a test to `tests/docs/test_vue_pages.py` that copies the published Markdown documents, root documents, `zensical.toml`, `pyproject.toml`, `.nav.yml` and the `web/docs-site` manifests of `REPO_ROOT` into a temporary repository, stubs git and npm, runs the strict Vue build, and asserts it passes with no missing heading anchor.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py -k published_documents`
- [x] 2.4 Add `MissingAnchor` and `SiteDefects.missing_anchors` to `src/devops_cli/docs/site.py`. In `src/devops_cli/docs/vue_pages.py`, keep each rendered page's heading ids, scan the staged Markdown links with `_LinkFinder`, resolve each relative link to a published page, record each absent anchor with source page, line and link, raise `DocsSiteError` in strict mode, and pass the list in `SiteDefects`. Add the warning and error messages to `src/devops_cli/lang/en/messages.py` and print one warning for each finding in `src/devops_cli/commands/docs.py`. Keep `tests/docs/test_site.py` passing with the new default empty list.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_vue_pages.py tests/docs/test_site.py tests/commands/test_docs_site.py`

## 3. Document heading ids and the strict anchor check (documents)

Kind: documents. Reads: `src/devops_cli/lang/en/help.py`, `docs/SDLC.md`, `docs/commands/docs.md`. Changes: `src/devops_cli/lang/en/help.py`, `docs/SDLC.md`, `docs/commands/docs.md`, `docs/CLI_REFERENCE.md`.

- [x] 3.1 State in `docs/SDLC.md` that the Vue renderer gives each heading the id that GitHub gives, that `devops docs site build --renderer vue --strict` fails on a relative link to an absent anchor of a published page and names the source file and the link, and that without `--strict` the build warns and continues.
  - Verification: `$ uv run pre-commit run rumdl-check --all-files`
- [x] 3.2 Update `HELP.docs.site_strict` in `src/devops_cli/lang/en/help.py` to name the missing heading-anchor check of the Vue renderer, then run `uv run devops docs generate` to regenerate `docs/commands/docs.md` and the generated reference pages.
  - Verification: `$ uv run devops docs check`
- [x] 3.3 Run the repository lint target over the changed files and the targeted tests.
  - Verification: `$ make lint`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run devops docs site build --renderer vue --strict --output "$(mktemp -d)"` and post one comment on #12223 with the exit code; it exits 0 and prints no warning of a missing heading anchor when the fix holds.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
