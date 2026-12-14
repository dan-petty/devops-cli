# Change: Show Whole Addresses in TF Drift and Graph Tables

## Why

Without a TTY or `COLUMNS`, Rich renders tables at width 80 and truncates cells with an ellipsis. Thus long OpenTofu addresses in `devops tf drift` and `devops tf graph` show the same cut prefix and cannot be told apart in job logs.

## What Changes

- Add `overflow` (`fold`, `crop`, `ellipsis`, `ignore`, default `ellipsis`) to `TableColumn` and `TablePayload.add_column`.
- Forward `overflow` to `Table.add_column` in `_add_table_column_to_table` and `_add_table_column`.
- Set `overflow="fold"` on the `Address`, `Depends On`, and `Impacted Address` columns of `devops tf drift` and `devops tf graph`.

## Impact

- Affected specs: `console-output`, `tf-drift`, `tf-graph-plan-json`.
- Affected code: `src/devops_cli/output/models.py`, `src/devops_cli/output/formatters/tables.py`, `src/devops_cli/commands/tf.py`.
- Affected tests: `tests/output/test_output.py`, `tests/tf/test_tf_analysis.py`.
