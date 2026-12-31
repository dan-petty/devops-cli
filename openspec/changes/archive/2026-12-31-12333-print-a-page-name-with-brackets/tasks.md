# Tasks

## 1. Print the four defect warnings with their brackets

Kind: behavior. Reads: `src/devops_cli/commands/docs.py`, `src/devops_cli/output/console.py`, `src/devops_cli/docs/site.py`, `src/devops_cli/docs/vue_pages.py`, `tests/commands/test_docs_site.py`, `tests/support/docs_site.py`. Changes: `tests/commands/test_docs_site.py`, `src/devops_cli/commands/docs.py`.

- [x] 1.1 Write the failing tests first in `tests/commands/test_docs_site.py`. Add three tests in the style of `test_a_site_build_without_strict_warns_on_a_page_that_no_tab_lists` and `test_vue_site_build_warns_on_a_link_to_a_missing_heading_anchor`. The first runs the Zensical renderer (`cli("docs", "site", "build", "--root", str(repo))`) with a fake `zensical build` answer that writes the built page `index.html` and the stale built page `docs/[draft] guide/index.html` through `write_files` and `built_page(..., commit="fedcba9")`, and asserts the output holds `docs/[draft] guide/` twice, for the outside-nav warning and for the without-build-commit warning. The second runs `--renderer vue` on a repository whose page `docs/[draft] guide.md` holds `<kbd>x</kbd>` at line 3, and asserts that the output holds `docs/[draft] guide.md`. The third runs `--renderer vue` on a repository whose page `docs/[draft] guide.md` holds the link `[b](guide/page.md#[no])` at line 7, and asserts that the output holds `docs/[draft] guide.md` and `guide/page.md#[no]`. Build the repository with `write_site_repository` plus one `write_files` call for the extra page. On the base, each test fails: Rich drops the bracket pair, so the output holds `docs/ guide/` and `guide/page.md#`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_docs_site.py` (fails before 1.2, passes after)
- [x] 1.2 Add `safe=True` to the four `print_warning` calls of `site_build` in `src/devops_cli/commands/docs.py:269-284`: the `site_outside_nav` loop, the `site_without_build_commit` loop, the `site_raw_html` loop and the `site_missing_anchor` loop. Change nothing else: not the message texts in `src/devops_cli/lang/en/messages.py`, not `print_warning` in `src/devops_cli/output/console.py`, not the defect detection in `src/devops_cli/docs/site.py` or `src/devops_cli/docs/vue_pages.py`, and not the `site_malformed_link` warning of #12293.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_docs_site.py`
  - Verification: `$ uv run ruff check src/devops_cli/commands/docs.py tests/commands/test_docs_site.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/docs.py`

## 2. Integration checks

Kind: other. Reads: `openspec/changes/12333-print-a-page-name-with-brackets/.openspec.yaml`. Changes: none.

- [x] 2.1 Run the test suite of the docs site and the documents check. Both pass on the base too.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_docs_site.py`
  - Verification: `$ uv run devops docs check && uv run devops openspec validate 12333-print-a-page-name-with-brackets --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12333-print-a-page-name-with-brackets` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/commands/test_docs_site.py` on `origin/main` and post in one comment on #12333 that the three tests of a page name with brackets pass. The result is the pytest summary line of that run.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
