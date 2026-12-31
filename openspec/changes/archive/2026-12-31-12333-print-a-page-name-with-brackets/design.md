# Design: #12333

## Context

See proposal.md - Why. `site_build` prints the four defect warnings through `print_warning` in `src/devops_cli/commands/docs.py:269-284`. `print_warning` takes `safe: bool = False` and gives it to `print` (`src/devops_cli/output/console.py:492-501`), which hands the message to Rich. Rich reads `[draft]` in a message as markup and drops it; a probe of `print_warning("The page docs/[draft] guide.md holds the raw HTML tag")` prints `! The page docs/ guide.md holds the raw HTML tag`, and the same call with `safe=True` prints the brackets.

The two nav defects and the two Vue defects name different values. `build_vue_docs_site` fills `outside_nav` with the URL path of each built page (`src/devops_cli/docs/vue_pages.py:1354-1359`). `check_built_site` fills `outside_nav` and `without_build_commit` with the URL path of each built page for the Zensical renderer (`src/devops_cli/docs/site.py:301-315`), and `build_vue_docs_site` sets `without_build_commit` to an empty list (`src/devops_cli/docs/vue_pages.py:1357`). `raw_html` and `missing_anchors` hold a `RawHtmlTag` and a `MissingAnchor` whose `page` is the Markdown path (`src/devops_cli/docs/vue_pages.py:1069`, `:1237-1259`).

## Goals / Non-Goals

- Goal: the four warnings show the page path, the page and the link as the repository holds them, with no other change to the output of `devops docs site build`.
- Non-goal: the warning texts in `src/devops_cli/lang/en/messages.py`, the escape path itself, and the `site_malformed_link` warning of #12293.

## Decisions

### Escape at the print call, not in the defect strings

Each of the four `print_warning` calls in `src/devops_cli/commands/docs.py:269-284` gets `safe=True`. The escape stays in one layer, `print` of the console module, and covers every value of the message: the page, the line, the tag and the link.

## Rejected alternatives

- Pre-escape the page and link fields with `rich.markup.escape` in the defect formatting of `site_build` (`src/devops_cli/commands/docs.py:269-284`): it adds an import and repeats the escape for each field, and a field that a later message adds stays unescaped. `safe=True` already exists at `src/devops_cli/output/console.py:498`.
- Change the message texts in `src/devops_cli/lang/en/messages.py:1518-1532`: the texts hold no brackets; only the Rich reading of the rendered message removes them.

## Risks / Trade-offs

- The scenario of the two nav warnings uses a built URL path `docs/[draft] guide/` and not a Markdown path: a defect of those two warnings holds the URL path (`src/devops_cli/docs/site.py:307-314`). The test writes that path in the built site folder of the fake Zensical build, in the form that `tests/support/docs_site.py` `write_files` and `built_page` give.
- `safe=True` shows any other bracket of a message as text. The four messages hold no bracket of their own (`src/devops_cli/lang/en/messages.py:1518-1532`), so no visible text changes.

## Tests of the plan

- `tests/commands/test_docs_site.py`: three tests. One runs the Zensical renderer on a built site with the page `docs/[draft] guide/` that no nav link lists and whose commit is another, and checks both nav warnings. One runs the Vue renderer on `docs/[draft] guide.md` with `<kbd>` at line 3 and checks the raw-HTML warning. One runs the Vue renderer on the same page with the link `guide/page.md#[no]` at line 7 and checks the missing-anchor warning.
- Each test fails before the change: the probe of the issue body and the probe of this plan show the output `docs/ guide.md` and `guide/page.md#`.
