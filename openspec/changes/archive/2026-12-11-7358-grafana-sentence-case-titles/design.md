## Context

`lint_dashboard` already runs design checks in `_check_design` for non-upstream dashboards.

## Decisions

- **Check titles on every panel (including rows) and descriptions on visualisation panels only**: Row panels are headings whose titles follow sentence case, while only visualisation panels hold data requiring a description.
- **Deterministic allowlist for acronyms, unit symbols, and proper names**: All-caps acronym tokens (`[A-Z0-9]{2,}s?`) and a constant set of mixed-case unit symbols and proper names (`GitHub`, `GraphQL`, `Valkey`, `Qdrant`, `Cloudflare`, `Service`, `Jobs`, etc.) remain permitted after the first word.
- **Skip upstream copy dashboards**: Consistent with `_check_design` in `lint_dashboard`.
