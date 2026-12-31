# Design

## Context

See `proposal.md` - Why. The nine option sites across eight commands that #12128 names have no host check at their option handling:

- `funnel_cmd` takes `--loki-url` at `src/devops_cli/commands/roadmap_eval_funnel.py:51-52`, resolves it at `:73`, and gives it to `funnel_report` at `:77`. `read_loki_funnel_totals` (`src/devops_cli/roadmap/job_funnel.py:882-887`) calls `query_loki_metrics`, which builds `<url>/loki/api/v1/query` at `src/devops_cli/k8s/logql.py:528`; the request catches only `httpx2.HTTPError` at `:538`.
- `grades_cmd` takes `--prometheus-url` at `src/devops_cli/commands/roadmap_eval_grades.py:87-89` and passes it to `grade_report` at `:153-160`. `grade_report` resolves it at `src/devops_cli/roadmap/job_grade_report.py:2434` and calls `read_prometheus_baselines` at `:2435`; that function constructs `PrometheusClient` at `:1272`, whose request catches only `httpx2.HTTPError` at `src/devops_cli/prometheus/client.py:216`. The sibling `--loki-url` already calls `service_base_url` at `src/devops_cli/commands/roadmap_eval_grades.py:119-120`.
- `grade_check_cmd` takes `--loki-url` at `src/devops_cli/commands/roadmap_step_grade_check.py:41-42` and `--prometheus-url` at `:44-46`. They reach `run_grade_check` at `:79`. `run_grade_check` resolves Loki at `src/devops_cli/roadmap/steps/grade_check.py:1084`, reads daily snapshots through `fetch_daily_snapshots` (`:635`) and `_snapshot_from_loki` (`:536`), and reads Prometheus through `_read_daily_baselines` (`:661-667`) and `read_prometheus_daily_baselines` (`src/devops_cli/roadmap/job_grade_report.py:1286-1291`).
- `outcome_fit_cmd` takes `--loki-url` at `src/devops_cli/commands/roadmap_step_outcome_fit.py:21-22` and gives it to `run_outcome_fit` at `:54`. `run_outcome_fit` resolves it at `src/devops_cli/roadmap/steps/outcome_fit.py:228` and `fetch_outcome_fit_jobs` (`:149-157`) reads Loki through `fetch_daily_snapshots` and `read_loki_window`.
- `usage_errors_cmd` takes `--loki-url` at `src/devops_cli/commands/roadmap_step_usage_errors.py:30-31` and gives it to `run_usage_errors` at `:63`. `build_usage_error_report` (`src/devops_cli/telemetry/usage_error_report.py:547`) resolves it and calls `_stream_loki_entries`, which reads `<url>/loki/api/v1/query_range`.
- `rollup_cmd` takes `--prometheus-url` at `src/devops_cli/commands/ai_gateway.py:948-950`, builds `prom_url` at `:975`, and gives it to `run_gateway_rollup` at `:1022`. `collect_gateway_failures` (`src/devops_cli/ai/gateway_rollup.py:220`) constructs `PrometheusClient`.
- `release_check_cmd` takes `--loki-url` at `src/devops_cli/commands/roadmap_step_release_check.py:24` and `--prometheus-url` at `:28`, and `_endpoints` (`src/devops_cli/roadmap/steps/release_check.py:190`) gives the two values to the clients unchanged.

`service_base_url(base_url, setting_name)` in `src/devops_cli/http/urls.py:133-152` parses the URL at `:143`, reads the scheme and host at `:144-145`, and raises `ConfigurationError` with `Invalid {setting_name} '<value>': must have http or https scheme and host` when the scheme is not `http` or `https` or there is no host. `ConfigurationError` is at `src/devops_cli/exceptions/config.py:10-27`, has error code `CONFIGURATION_ERROR`, and inherits from `DevOpsCLIError` and `ValueError`. It does not read `parts.port`, and it does not catch the `ValueError` that `urlsplit` raises for an unclosed IPv6 bracket.

The base command `devops roadmap eval funnel` reads GitHub before Loki, and `devops roadmap step grade-check` reads GitHub before its Loki and Prometheus histories, so a live run of either without a GitHub login stops at the login first. The direct Loki and Prometheus probes in the proposal show the same `httpx2.InvalidURL` that the client paths reach.

## Goals / Non-Goals

**Goals:**

- Refuse an invalid service URL option at the option handling of the eight commands named in #12128, before the dry-run plan and before any HTTP or store request.
- Use `service_base_url` with the option name as the setting name, so the error names the option and exits with status 1.
- Refuse an invalid port and an unclosed IPv6 bracket in `service_base_url` with `ConfigurationError` that names the setting.
- Keep the current request path, output and exit status for a URL with the `http` or `https` scheme, a host and a valid port.

**Non-Goals:**

- Change the request-site `except` clauses in `src/devops_cli/k8s/logql.py`, `src/devops_cli/prometheus/client.py` or any roadmap step module.
- Add a check to a client or to `resolve_loki_url` that serves callers outside the eight commands.
- Change configuration loading or the URL validation of settings such as `loki.url` and `prometheus.url`.

## Decisions

### D1: Validate at the option handling of the eight commands

At the start of each command, after any existing `--dry-run` with `--confirm` guard and before the dry-run branch, any repository resolution and any request, call `service_base_url(value, option_name)` when the option `is not None`. Discard the return value so the URL text and the request path stay as today.

- `funnel_cmd`: `service_base_url(loki_url, "--loki-url")` before `parse_since` and `resolve_loki_url`.
- `grades_cmd`: `service_base_url(prometheus_url, "--prometheus-url")` beside the existing `--loki-url` call at `src/devops_cli/commands/roadmap_eval_grades.py:119-120`, before `resolve_format` and `resolve_loki_url`.
- `grade_check_cmd`: `service_base_url(loki_url, "--loki-url")` and `service_base_url(prometheus_url, "--prometheus-url")` after the `dry_run and confirm` guard, before `_repositories`.
- `outcome_fit_cmd`: `service_base_url(loki_url, "--loki-url")` after the `dry_run and confirm` guard, before `_repositories`.
- `usage_errors_cmd`: `service_base_url(loki_url, "--loki-url")` after the `dry_run and confirm` guard, before `_repository`.
- `rollup_cmd`: `service_base_url(prometheus_url, "--prometheus-url")` at the start of the function before `resolve_rollup_day` and `load_settings`.
- `release_check_cmd`: `service_base_url(loki_url, "--loki-url")` and `service_base_url(prometheus_url, "--prometheus-url")` after the `dry_run and confirm` guard and before the dry-run branch.

Import `service_base_url` from `devops_cli.http.urls` at module level in `roadmap_eval_funnel.py`, `roadmap_step_grade_check.py`, `roadmap_step_outcome_fit.py` and `roadmap_step_usage_errors.py`. It is already imported in `roadmap_eval_grades.py:19` and `ai_gateway.py:65`. Use `is not None` so an explicit empty option is refused instead of falling back to the configured URL.

### D2: Extend `service_base_url` without changing its missing-host message

Change the body of `service_base_url` (`src/devops_cli/http/urls.py:142-152`) to this shape:

```python
    try:
        parts = urllib.parse.urlsplit(clean)
        scheme = parts.scheme.lower()
        hostname = parts.hostname
        _ = parts.port
    except ValueError as exc:
        raise ConfigurationError(
            f"Invalid {setting_name} '{base_url}': must have http or https scheme, host and valid port",
            key=setting_name,
        ) from exc
    if scheme not in ("http", "https") or not parts.netloc or not hostname:
        raise ConfigurationError(
            f"Invalid {setting_name} '{base_url}': must have http or https scheme and host",
            key=setting_name,
        )
```

Reading `parts.hostname` and `parts.port` inside the `try` block makes `urlsplit`, `hostname` and `port` raise their `ValueError` there: `Invalid IPv6 URL` for `http://[2001:db8::1`, `Port could not be cast to integer value as 'abc'` for `:abc`, and `Port out of range 0-65535` for `:99999`. The `raise` stays outside the `try` block because `ConfigurationError` is itself a `ValueError` subclass (`src/devops_cli/exceptions/config.py:10`); placing it inside would catch the project's own error. The missing-host branch keeps its current message and detail key, and the new branch names the setting and chains the cause with `from exc`.

### D3: Reuse the shared check and add no second host check

Each command calls `service_base_url` directly with its option name and adds no local URL parser, no second message and no `except httpx2.InvalidURL`. The error for a missing host is `Invalid --loki-url 'https:/example.org': must have http or https scheme and host`, with the matching option name in each other command. The error for an invalid port or an open bracket names the option and states that the URL must have an `http` or `https` scheme, a host and a valid port.

### D4: Leave clients and request handlers unchanged

The fix sits at the option boundary. `query_loki_metrics` at `src/devops_cli/k8s/logql.py:538` and `PrometheusClient._get_json` at `src/devops_cli/prometheus/client.py:216` keep their `HTTPError` handling. A hosted URL with an answer or a connection error follows the same path as today.

### D5: Test the failing behavior of each option on the base

For each corrected option, the test uses the shared `cli` fixture or the module's existing `CliRunner` and a fake transport that records calls, and asserts exit status 1, the option name in the error, no `UNEXPECTED_ERROR`, and no request. On the base, each test fails:

- `eval funnel --loki-url`: with a GitHub answer and a Loki client that raises on `https:/example.org`, the command ends with `UNEXPECTED_ERROR`; the test fails on the missing `Invalid --loki-url` and on the recorded GitHub call.
- `eval grades --prometheus-url`: with `serve_grade_replies(web)` answering the Loki queries, the base reaches `read_prometheus_baselines` and ends with `UNEXPECTED_ERROR`; the test fails.
- `step grade-check --loki-url`: the base gives the invalid URL to the Loki client and ends with `UNEXPECTED_ERROR`; the test fails.
- `step grade-check --prometheus-url`: with a Loki answer on the fake transport, the base reaches `read_prometheus_daily_baselines` and ends with `UNEXPECTED_ERROR`; the test fails.
- `step outcome-fit --loki-url`, `step usage-errors --loki-url`, `ai gateway rollup --prometheus-url`: the `UNEXPECTED_ERROR` reproduces directly on the base; each test fails.
- `step release-check --loki-url` and `--prometheus-url`: the base gives the invalid URL to the Loki or Prometheus client; each test fails.
- `service_base_url`: the base returns `http://example.com:abc` and `http://example.com:99999` unchanged and raises a bare `ValueError` for `http://[2001:db8::1`; the invalid-port and open-bracket tests fail.

## Rejected alternatives

- **Add `httpx2.InvalidURL` to each request `except` clause.** At `src/devops_cli/k8s/logql.py:538-539` the handler wraps an error with `service_error("Loki", exc, setting="loki.url")`, which names the setting and not `--loki-url`; at `src/devops_cli/prometheus/client.py:216-217` the handler names `prometheus.url`, not `--prometheus-url`. Repeating the clause at each site also misses the dry-run path and the requirement that one shared check name the option.
- **Validate inside `query_loki_metrics`, `PrometheusClient`, `resolve_loki_url` or the roadmap step modules.** Those functions serve callers outside the eight commands and do not receive the CLI option name; `resolve_loki_url` at `src/devops_cli/k8s/logql.py:569-572` also returns the configured `loki.url`. Validation there changes other callers and cannot name the option.
- **Add a separate URL validator or a port regular expression.** `service_base_url` already checks the scheme and host and names the setting at `src/devops_cli/http/urls.py:145-148`. A second parser can disagree with `urlsplit` and duplicates the message; the issue asks for no second check. The extension is about ten lines in the existing helper.
- **Let `ValueError` propagate from the new port and bracket cases.** The command wrapper maps an unhandled exception to `UNEXPECTED_ERROR` with exit status 1, which is the defect that #12128 removes. Catching `ValueError` and raising `ConfigurationError` gives the required typed input error that names the setting.

## Risks / Trade-offs

- A non-HTTP scheme such as `k8s://` is also refused by `service_base_url`, not only a missing host. This matches the existing capability requirement "A service URL that is not HTTP stops the command before a request" and the shared check.
- An explicit empty option is refused instead of falling back to the configured URL, because the check uses `is not None`.
- A port of `0` is still accepted by `parts.port` and keeps the current behavior; the check refuses only values that `parts.port` rejects or that are outside 0 through 65535.
- A direct library caller of `query_loki_metrics`, `PrometheusClient` or a roadmap step function still gets the old `InvalidURL` escape. #12128 stays at the command options and does not change those clients.
- The funnel and grade-check tests need a fake GitHub answer or a fake Loki answer to reach the defect on the base; this is test scaffolding only and adds no product branch.

## Open Questions

None.
