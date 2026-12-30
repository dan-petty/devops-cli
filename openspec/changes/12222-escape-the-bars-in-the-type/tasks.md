# Tasks

## 1. Escape the bars in the parameter tables

- [ ] 1.1 Add `test_the_option_row_of_a_choice_parameter_holds_four_cells` to `tests/docs/test_docs.py`. It renders the argument table and the option table of one parameter whose `type_name` is `choice (json|table|yaml|yml)`, whose `default` is `table` and whose `description` is `Output format type (json, table, yaml, yml).`, and it parses each table with `MarkdownIt("gfm-like").enable("table")`. It reads the `inline` token of each cell of the body row and asserts four cells, `choice (json|table|yaml|yml)` in the second cell and the full description in the fourth. The test fails on the current generator, whose type cell splits the row into `` `choice (json ``, `table` and `yaml`.
  Verification: `$ uv run pytest -n 4 tests/docs/test_docs.py -k option_row_of_a_choice_parameter`
- [ ] 1.2 Wrap each cell of both parameter tables in `DocGenerator._append_params_tables` (`src/devops_cli/docs/generator.py:729`) with `_cell()`: the type cell of the argument table (line 742), the type cell of the option table (line 759) and the default cell of the option table (line 760). The page text of a cell without a bar stays the same.
  Verification: `$ uv run pytest -n 4 tests/docs/test_docs.py -k option_row_of_a_choice_parameter`
- [ ] 1.3 Add `test_no_generated_command_page_row_holds_more_cells_than_its_heading` to `tests/docs/test_docs.py`. It writes every page that `generate_all_docs` builds into a temporary directory, then counts the cells of each table row on the bars that no backslash escapes and compares the count with the first row of the same table. It asserts that no row holds more cells than its heading, and that the same scan reports one row of a fixture page that holds the type cell `choice (json|table|yaml|yml)` with no escape, as `docs/commands/ai.md:93` did.
  Verification: `$ uv run pytest -n 4 tests/docs/test_docs.py -k no_generated_command_page_row`

## 2. Regenerate the command pages

- [ ] 2.1 Run `uv run devops docs generate` and commit the pages below `docs/commands/`, so each type cell of a list of choices reads `choice (json\|table\|yaml\|yml)` and the row keeps its default and its description.
  Verification: `$ uv run devops docs check`
- [ ] 2.2 Run the docs hook on the whole tree to prove that the committed pages match the generator and the Markdown checks pass.
  Verification: `$ uv run pre-commit run docs-check --all-files --hook-stage manual`

## Workflow follow-up

- Pending an agent: post one comment on the item with the result of `uv run devops docs check` and of the count of rows below `docs/commands/` that hold more cells than the heading of their table, which must be zero.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
