# Proposal

## Why

`devops docs generate` writes the type of an option that has a list of choices as `choice (json|table|yaml|yml)` into a Markdown table cell and does not escape the bars. GitHub Flavored Markdown splits a table cell at each bar, also inside a code span, so the row holds more cells than its heading and the page drops the default and the description of the option. A probe of this checkout counts 206 such rows in 25 pages below `docs/commands/`; the issue names 205 at 3f1241871, with 64 in `ai.md` and 27 in `roadmap.md`. The published command reference then shows no description for each of these options. This change closes #12222.

## What Changes

- `DocGenerator._append_params_tables` in `src/devops_cli/docs/generator.py` passes the type cell of the argument table and the type cell and the default cell of the option table through `_cell()`, which the description cells already use and which joins the text to one line and escapes each `|`. No other cell of the two tables is left raw.
- One test in `tests/docs/test_docs.py` renders the argument and option rows of a parameter whose type is `choice (json|table|yaml|yml)` and parses them with the table rule of `markdown-it-py`. The row holds four cells and the last cell holds the full description.
- One test in `tests/docs/test_docs.py` scans the tables below `docs/commands/` and fails when a row holds more cells than its heading, with a negative control that a fixture row with an unescaped bar fails the same scan.
- The command pages below `docs/commands/` are generated again, so each type cell reads `choice (json\|table\|yaml\|yml)` and keeps its default and its description.

The generator is code that the `docs-cli-reference` capability describes, and the text it writes into a generated page is observable, so the change carries a spec delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-cli-reference`: two new requirements state that each cell of the argument table and of the option table of a command page escapes its bars, and that a table row below `docs/commands/` holds no more cells than its heading.

## Impact

`src/devops_cli/docs/generator.py`, the generated pages below `docs/commands/`, and the tests under `tests/docs/test_docs.py`. No dependency, no new module, no new command, no option and no message.

The change fits one pull request.

## Feasibility

The premise was confirmed against this checkout:

- `src/devops_cli/docs/generator.py:341` defines `_cell(text)`, which returns `" ".join(text.split()).replace("|", "\\|")`, and `_append_params_tables` at line 729 calls it on the description cells only (lines 744 and 761). The type cell at lines 742 and 759 and the default cell at line 760 interpolate `a.type_name`, `o.type_name` and `o.default` raw.
- `_format_click_type` at `src/devops_cli/docs/generator.py:274` and `_format_annotation_type` at `:321` and `:323` build the type name as `choice (json|table|yaml|yml)` from a Click `Choice`, a `Literal` or an `Enum`, which puts the bars into the cell. `docs/commands/ai.md:93` holds such a row today: `` | `--format`, `-f` | `choice (json|table|yaml|yml)` | `table` | Output format type (json, table, yaml, yml). | ``.
- A probe of the plan run with `markdown-it-py` 4.3.0 (the version in `uv.lock:2153`) and its `table` rule on that row returns four cells whose text is `` `choice (json ``, `table`, `yaml` and `` `--format`, `-f` ``: the parser cuts the row at the bar of the code span and drops what follows the heading count. The same probe splits each page below `docs/commands/` on the unescaped bars and finds 206 rows in 25 files that hold more cells than the heading of their table, which agrees with the count of the issue.
- `rumdl` 0.4.5 reports no issue for such a table, so the `rumdl-check` hook of `.pre-commit-config.yaml:79` passes on the faulty pages.

**Premise verdict:** holds

## Existing Tool Considered

The alternatives check of 2026-12-30 in the issue body gives the verdict `none` and names no tool: the change escapes the bars with the `_cell()` helper that the project already calls on the description cells. It builds no code of its own and deletes none.
