# Design

## Decisions
- Define `SerializationFormat(StrEnum)` in `src/devops_cli/output/serialization.py` with members `JSON = "json"`, `TABLE = "table"`, `YAML = "yaml"`, and `YML = "yml"` (`{m.value for m in SerializationFormat} == CONST_OUTPUT_FORMATS | {"yml"}`). Define reusable subset enums (`TableJsonFormat`, `TableJsonYamlFormat`, etc.) in `serialization.py` and single-command format enums in their command modules where formats differ (`ai.read`, `ai.ast.graph`, `scan.sbom`, `scan.aibom`, `k8s.logs`, `k8s.catalog`, `pr.monitor`, `docs.generate`, `benchmark`, `ai_cost`, `ai_research`).
- Set `case_sensitive=False` on every `--format` `typer.Option(...)` so uppercase values like `--format JSON` succeed, and store enum values directly in `resolve_format`/`normalize_format` call sites without changing string compatibility (`StrEnum` subclasses `str`).
- Replace hardcoded `"Output format (table, json, yaml, csv)"` help strings in `tf.py` and `status_cmd.py` with `HELP.options.format_type` and remove `"markdown"` from `HELP.options.format_type` (`"Output format type (json, table, yaml, yml)."`).

## Rejected alternatives
- Updating help strings only leaves plain `str` options and continues to let wrong values fail at exit 1 instead of Click usage exit 2.
- One shared enum across all commands would break commands that accept `text`, `markdown`, `prometheus`, `dot`, or `cyclonedx`.
