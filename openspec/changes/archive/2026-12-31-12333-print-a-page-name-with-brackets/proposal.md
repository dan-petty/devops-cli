# Proposal: #12333

## Why

`devops docs site build` prints one warning for each defect of a page through `print_warning` in `src/devops_cli/commands/docs.py:269-284`. Rich reads a pair of square brackets in the message as markup and removes it, so a page named `docs/[draft] guide.md` prints as `docs/ guide.md` and the link `guide/page.md#[no]` prints as `guide/page.md#`. The operator then looks for a page or a link that does not exist. The fix of #12333 makes each warning name the value as the repository holds it.

## What Changes

- The four `print_warning` calls of `site_build` in `src/devops_cli/commands/docs.py:269-284`, for `site_outside_nav`, `site_without_build_commit`, `site_raw_html` and `site_missing_anchor`, pass `safe=True`, the escape path that `print_warning` already has (`src/devops_cli/output/console.py:492-501`). The warning messages themselves do not change.
- One test per warning path in `tests/commands/test_docs_site.py` runs the command on a repository whose defect holds a bracket pair and checks that the output holds the page name, or the link, as it stands in the repository.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: the four defect warnings of `devops docs site build` print the page path, the page and the link of the defect exactly as the repository holds them, brackets included.

## Impact

- Changed source: `src/devops_cli/commands/docs.py` (four keyword arguments).
- Tests: `tests/commands/test_docs_site.py`.
- No change to the message texts in `src/devops_cli/lang/en/messages.py`, to `print_warning` in `src/devops_cli/output/console.py` or to the defect detection in `src/devops_cli/docs/site.py` and `src/devops_cli/docs/vue_pages.py`.
- No new dependency, setting, manifest or network egress. `devops docs site build` keeps the same exit codes and the same defects.

## Feasibility

**Premise verdict:** holds

- The premise holds against devops-cli 0.460.10 in this checkout. A probe of `print_warning` with the message of `site_raw_html` prints `! The page docs/ guide.md holds the raw HTML tag` for the page `docs/[draft] guide.md`; with `safe=True` it prints `docs/[draft] guide.md`. The probe ran `uv run python` against `src/devops_cli/output/console.py:492-501`.
- A probe of `devops docs site build --renderer vue` on a repository with the page `docs/[draft] guide.md` holding `<kbd>x</kbd>` at line 3 and the link `[b](guide/page.md#[no])` at line 7 prints exactly the two warnings of the issue body, with the bracket pairs gone (`site_raw_html` twice for the tag and its closing tag, `site_missing_anchor` once).
- `build_vue_docs_site` fills `outside_nav` with the URL path of each built page (`src/devops_cli/docs/vue_pages.py:1354-1359`) and sets `without_build_commit` to an empty list (`:1357`). Both nav defects are filled by the Zensical renderer (`src/devops_cli/docs/site.py:301-315`), and a probe of a Zensical build that writes the built page `docs/[draft] guide/index.html` prints `! The nav lists no link to the page docs/ guide/.` and `! The page docs/ guide/ does not hold the build commit.`. The nav warnings therefore name a built URL path with a trailing slash, and the other two warnings name the Markdown file.
- The warning `site_malformed_link` of #12293, which the issue names as the example of a correct warning, is not in this checkout (`git grep -n site_malformed_link src/` finds no match). This change does not use it.
- One pull request; no dependency. #12293 (`open`) touches different calls of `site_build` and neither change needs the other.
- Left out: no test of the message texts, which do not change.

## Existing Tool Considered

The alternatives check in the issue body records verdict `none` and finds no tool, and the issue names the internal `print_warning(safe=True)` escape path. `safe=True` is the escape that Rich offers for a message that must show its brackets (`console.py:492-501`). This change builds no tool and adds no library. Cost: about 2,000 tokens to build, 1,000 tokens to keep and fix, and about 20 minutes elapsed. Internal code deleted: none.
