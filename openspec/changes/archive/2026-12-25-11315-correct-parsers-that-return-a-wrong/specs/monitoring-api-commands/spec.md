# Spec Delta

## MODIFIED Requirements

### Requirement: Prometheus range commands parse relative, Unix, and RFC 3339 time options
`devops prometheus query-range` (`--start`, `--end`) and `devops prometheus analyze` (`--start`) SHALL use `parse_time_option` to convert relative durations, keep non-negative Unix timestamps, convert offset-aware RFC 3339 timestamps, default omitted `--end` to current Unix seconds, emit identical timestamps in `--dry-run`, exit 2 before HTTP calls on invalid values, and document all three forms in help and generated docs.

#### Scenario: Time options parse consistently across live requests and dry runs
- **WHEN** `devops prometheus query-range` and `analyze` receive relative durations (`2h`, `1h`), plain Unix timestamps (`1764806400`), offset-aware RFC 3339 strings, omitted `--end`, or invalid values (`not-a-time`, `1M`, `2H`)
- **THEN** valid options resolve to matching Unix timestamps in both live HTTP requests and `--dry-run`, invalid options exit 2 before any request, and `devops docs check` passes
