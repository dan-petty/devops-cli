## 1. Fail-First Tests

- [x] 1.1 Add width-80 tests for `devops tf drift`, `devops tf graph`, and `devops tf graph --resource` in `tests/tf/test_tf_analysis.py`.
- [x] 1.2 Add `TableColumn.overflow` tests in `tests/output/test_output.py`.

## 2. Implementation

- [x] 2.1 Add `OverflowMethod` and `overflow` to `TableColumn`, `TablePayload.add_column`, and `_add_table_column_to_table` in `src/devops_cli/output/models.py`.
- [x] 2.2 Forward `overflow` in `_add_table_column` in `src/devops_cli/output/formatters/tables.py`.
- [x] 2.3 Use `TableColumn(..., overflow="fold")` for address columns in `src/devops_cli/commands/tf.py`.

## 3. Verification

- [x] 3.1 Run pytest, ruff, mypy, and fail-to-pass verification.
