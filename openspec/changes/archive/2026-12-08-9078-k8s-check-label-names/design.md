# Design

## Decisions

- A negative lookbehind `(?<![A-Za-z0-9_:])` on `SERIES_NAME_PATTERN`. A Prometheus name holds only letters, digits, `_` and `:`, so a `devops_cli_` that follows one of these characters is inside a longer name, such as a label name or a recording rule name, and is not a series that the product sends.
- The pattern keeps its name and its export, so no caller changes.

## Rejected alternatives

- Parse each `expr` with a PromQL parser and read only the metric names. No PromQL parser is a dependency of the product, and the check needs only the names that start a token.
- A list of known label names to skip. Each new label name would need an edit, and the cause is the missing boundary.
