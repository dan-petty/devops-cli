## ADDED Requirements

### Requirement: Table column overflow setting
`TableColumn` SHALL accept an `overflow` value from `fold`, `crop`, `ellipsis`, and `ignore`, with default `ellipsis`. Both `_add_table_column_to_table` and `_add_table_column` SHALL forward `overflow` to `Table.add_column`.

#### Scenario: Default ellipsis and explicit fold
- **WHEN** a test builds a `TableColumn` with no `overflow` and a `TableColumn` with `overflow="fold"` and renders both at width 80
- **THEN** the default column cuts a 60-character address with an ellipsis, and the folded column renders the address with no ellipsis
