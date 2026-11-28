# Design

## Decisions
- **Add `devops ci freshness --report <path>` backed by `src/devops_cli/ci/renovate.py`**: Keeping `devops ci outdated` intact for local `uv tree --outdated` checks avoids breaking local workflows while giving the homelab Renovate runner (`dan-petty/homelab#95`) a clean CLI entrypoint taking an explicit `--report` path.
- **Name total tracked gauge `devops_cli_dependencies_tracked`**: `INSTRUMENTS` enforces that only counters end in `_total` (`test_a_counter_name_ends_in_total_and_no_other_name_does`); naming the gauge `devops_cli_dependencies_tracked` preserves clarity without conflicting with counter naming rules.
- **LibYears and oldest pending age aggregation**: Emit `devops_cli_dependencies_libyears` when the report provides a manager-level `libYears` or per-package-file values (summing package-file `libYears` under the manager), omitting any manager without a `libYears` value so unmeasured managers are not reported as 0. Compute `devops_cli_dependency_update_oldest_pending_seconds` as seconds since the minimum `releaseTimestamp` among pending updates for that repository, skipping updates without `releaseTimestamp` and emitting `0` when none exist.
- **Grafana panel in `devops-cli.json` reading `last_over_time(...[$__range])` grouped `by (repository, manager)`**: Matches the dashboard linter rules and OTLP sparse snapshot gauge semantics (`devops_cli_*`, `{job=~"$job"}`), tested via `tests/fixtures/dashboard_queries/devops-cli.yaml` and `promtool`.
- **Fail closed before emitting metrics**: Missing or malformed Renovate reports exit 1 naming the path and send no dependency gauge so stale/partial failures never look up to date.

## Rejected alternatives
- **Overload `devops ci outdated --report`**: Rejected because `outdated` runs `uv tree --outdated` directly on local Python dependencies.
- **Emit `0` libYears when absent**: Rejected because missing data differs from zero debt.
- **Retain `Dependency Freshness` job in `.github/workflows/ci.yml`**: Rejected because it only prints a log and is superseded by OTLP export from the homelab Renovate workload.
