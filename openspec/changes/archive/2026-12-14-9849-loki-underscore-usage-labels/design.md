# Design: #9849

## Decisions

1. **Lookup order in `_field()`**: Check `usage.<name>` first (JSON/OTLP attributes), then `usage_<name>` (Loki OTLP stream labels), then bare `<name>` (logfmt lines). This preserves backwards compatibility with existing JSON and logfmt inputs while fixing live Loki streams.
2. **Keep `USAGE_ERRORS_LOGQL` unchanged**: Retain `{service_name="devops-cli"} |= "cli_usage_error"` so existing query plans and tests remain stable while fixing the silent drop of all `devops-cli` Loki entries.
