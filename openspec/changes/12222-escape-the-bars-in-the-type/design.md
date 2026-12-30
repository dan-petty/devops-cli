# Design

## Escape the bars in one place

`_cell()` at `src/devops_cli/docs/generator.py:341` is the helper that the generator already calls on
the description cells of both parameter tables (`generator.py:744`, `generator.py:761`). It joins the
text to one line and replaces each `|` with `\|`, which is the escape that GitHub Flavored Markdown
reads inside a table cell. `_append_params_tables` at `generator.py:729` calls it on no other cell, so
the type cell (`generator.py:742`, `generator.py:759`) and the default cell (`generator.py:760`) keep
their raw text.

The change wraps the type cell of the argument table, the type cell of the option table and the
default cell of the option table in `_cell()` as well. One escaping path then serves the whole table,
and a type name that a future option builds with bars needs no second edit.

The `_cell()` call does not change the text of a cell that holds no bar, so the pages that are correct
today keep their bytes.

## Proof of the fault

`markdown-it-py` 4.3.0 (`uv.lock:2153`) is a dependency of the project. Its `gfm-like` preset with the
`table` rule returns one `inline` token for each cell of a row, and it cuts the row at the bar of the
type cell of the option `--format` in `docs/commands/ai.md:93`:

| Cell of the row | Token index | Cell text |
| :--- | :--- | :--- |
| 1 | 411 | `` `--format`, `-f` `` |
| 2 | 414 | `` `choice (json `` |
| 3 | 417 | `` `table` `` |
| 4 | 420 | `` `yaml` `` |

The default and the description are gone. The parser stops at the four cells that the heading of the
table names, which is why the row shows a clean count of cells to that parser while the page has lost
two values.

Sample source: https://markdown-it-py.readthedocs.io/en/latest/using.html — each cell of a table row is
one `inline` token and its `content` is the source text of that cell.

`rumdl` 0.4.5 reports no issue for such a table, so the `rumdl-check` hook of
`.pre-commit-config.yaml:79` passes on the faulty pages. No hook of the repository detects the fault,
so the change adds its own check.

## The scan of the command pages

A scenario of the delta requires that no row below `docs/commands/` holds more cells than its heading.
`markdown-it-py` cannot show that, because it truncates the row at the heading count. The test
therefore counts the cells of a row on the bars that no backslash escapes, and compares the count with
the first row of the same table. It writes the pages that `generate_all_docs` builds into a temporary
directory, so it reads the text of the generator and not the committed files, and it carries a fixture
page that holds the unescaped type cell of `docs/commands/ai.md:93`, which the same scan must report.
A scan that reports nothing is then a fault of the scan and not a fault of the pages. That the
committed pages below `docs/commands/` match the generator is the work of `uv run devops docs check`.

## Rejected alternatives

- **A new helper that escapes bars in a cell.** `_cell()` at `generator.py:341` already does the work,
  and a second helper can escape a bar differently, so one table can hold two forms of the same text.
  The change adds no helper.
- **Escape only the type cell.** The default cell at `generator.py:760` interpolates `o.default` raw,
  and a default value that a command computes can hold a bar. The change wraps every cell that the two
  tables build from project text, so no second escaped value waits for its own fix.
- **Escape the bars with a step after `docs generate`.** `uv run devops docs check` compares the pages
  with the text of the generator, so a page that a separate step edits fails the check, and a second
  generator run rewrites the bars. The fault belongs at the cell.

## Open questions

None.
