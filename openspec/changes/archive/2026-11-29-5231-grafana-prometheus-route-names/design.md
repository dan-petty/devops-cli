# Design

## Decisions
- Use dedicated Typer subgroups `alert-rules` and `datasources` on `grafana.app`, and `rules` and `targets` on `prometheus.app`, each configured with `new_typer(..., no_args_is_help=True)` and a `list` leaf command.
- Rename `@dashboards_app.command("export")` to `@dashboards_app.command("get")` (`dashboards_get`) and `@dashboards_app.command("import")` to `@dashboards_app.command("update")` (`dashboards_update`).
- Keep existing `plan_grafana_*` and `plan_prometheus_*` helper names and `CONST_MCP_EXPOSURE_TABLE` entries (`grafana dashboards list`, `prometheus query`) intact, updating rendered CLI labels (`render_request_plan(...)`) to match the new CLI paths.
- Register the five single-route noun/verb commands (`grafana alert-rules list`, `grafana dashboards get`, `grafana datasources list`, `prometheus rules list`, `prometheus targets list`) in `COVERED_API_COMMANDS` in `tests/commands/test_api_command_names.py`, and verify `grafana dashboards update` against `POST /api/dashboards/db` in `tests/commands/test_grafana.py`.

## Rejected alternatives
- **Keeping compatibility aliases (`alerts`, `dashboards export`, `dashboards import`, top-level `datasources`/`rules`/`targets` commands)**: rejected because ADR 0037 and `#5231` require clean route names without legacy leaf aliases, and keeping both would pollute `--help` output and command docs.
- **Placing `dashboards update` in `COVERED_API_COMMANDS`**: rejected because `POST /api/dashboards/db` derives `db create` under the generic route parser whereas Grafana uses `/api/dashboards/db` for dashboard upsert/update.
