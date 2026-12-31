# Proposal: #12128

## Why

`httpx2` 2.18.4 raises `httpx2.InvalidURL`, which is not a subclass of `httpx2.HTTPError`, for a URL that has a scheme and no host such as `https:/example.org`. The request error handlers of the Loki and Prometheus clients catch only `HTTPError` (`src/devops_cli/k8s/logql.py:538`, `src/devops_cli/prometheus/client.py:216`). Two service URL options named in #12128 let that error escape as `UNEXPECTED_ERROR`: `--loki-url` of `devops roadmap eval funnel` and `--prometheus-url` of `devops roadmap eval grades`. Five other service URL options that the issue did not run have the same missing check at their option handling. The shared `service_base_url` check in `src/devops_cli/http/urls.py:133` also accepts an invalid port and raises a bare `ValueError` for an unclosed IPv6 bracket.

#12059 is closed, and its check is merged through #12127 in this branch. #12128 carries the remaining two run options, the five options that were not run, and the two gaps in the shared check.

## What Changes

- Call the existing `service_base_url` check at the option handling of eight commands, before the dry-run plan and before any HTTP request, naming the option:
  - `--loki-url` in `devops roadmap eval funnel` (`src/devops_cli/commands/roadmap_eval_funnel.py`)
  - `--prometheus-url` in `devops roadmap eval grades` (`src/devops_cli/commands/roadmap_eval_grades.py`)
  - `--loki-url` and `--prometheus-url` in `devops roadmap step grade-check` (`src/devops_cli/commands/roadmap_step_grade_check.py`)
  - `--loki-url` in `devops roadmap step outcome-fit` (`src/devops_cli/commands/roadmap_step_outcome_fit.py`)
  - `--loki-url` in `devops roadmap step usage-errors` (`src/devops_cli/commands/roadmap_step_usage_errors.py`)
  - `--prometheus-url` in `devops ai gateway rollup` (`src/devops_cli/commands/ai_gateway.py`)
  - `--loki-url` and `--prometheus-url` in `devops roadmap step release-check` (`src/devops_cli/commands/roadmap_step_release_check.py`)
- The five options that were not run are inspected in their handlers. Each of the five passes its value to a Loki or Prometheus client without an earlier host check, so each gets the same check as the two run options. The existing `--loki-url` check of `devops roadmap eval grades` stays as it is.
- A refused option raises `ConfigurationError`, which exits with status 1 and prints `Invalid <option> '<value>': ...` with no `UNEXPECTED_ERROR` and no request sent. The change adds no second host check and no request-site `except` for `httpx2.InvalidURL`.
- `service_base_url` catches the `ValueError` that `urlsplit`, `hostname` and `port` raise for a malformed URL or an invalid port, and raises `ConfigurationError` that names the setting. It keeps its current result for a URL with the `http` or `https` scheme, a host and a valid port.
- This changes the exit status, output and request count that a person observes in the eight commands and the shared check, so the change has a spec delta in the existing `configured-service-urls` capability.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `configured-service-urls`: the eight named commands refuse an invalid service URL option with a `ConfigurationError` that names the option before a request, the shared service URL check refuses an invalid port and an unclosed IPv6 bracket with a `ConfigurationError` that names the setting, and a URL with a host keeps the current behavior.

## Impact

- Changed source: `src/devops_cli/http/urls.py`, `src/devops_cli/commands/roadmap_eval_funnel.py`, `src/devops_cli/commands/roadmap_eval_grades.py`, `src/devops_cli/commands/roadmap_step_grade_check.py`, `src/devops_cli/commands/roadmap_step_outcome_fit.py`, `src/devops_cli/commands/roadmap_step_usage_errors.py`, `src/devops_cli/commands/ai_gateway.py`, `src/devops_cli/commands/roadmap_step_release_check.py`.
- Tests: `tests/http/test_urls.py`, `tests/commands/test_roadmap_eval_funnel.py`, `tests/commands/test_roadmap_eval_grades.py`, `tests/commands/test_roadmap_step_grade_check.py`, new `tests/commands/test_roadmap_step_outcome_fit.py`, `tests/commands/test_roadmap_step_usage_errors.py`, `tests/monitoring/test_gateway_rollup.py`, `tests/commands/test_roadmap_step_release_check.py`.
- No change to `src/devops_cli/k8s/logql.py`, `src/devops_cli/prometheus/client.py`, or the roadmap step and gateway rollup modules that make the requests.
- No new dependency, setting, manifest, network egress or generated document change.

## Feasibility

**Premise verdict:** holds

- This checkout runs `httpx2` 2.18.4, the version of `uv.lock`. The probe `uv run python -c "import httpx2; print(httpx2.__version__); print(issubclass(httpx2.InvalidURL, httpx2.HTTPError))"` prints `2.18.4` and `False`.
- The two named failures reproduce on this branch at `be61d659a`:
  - `uv run python -c "from devops_cli.roadmap.job_grade_report import read_prometheus_baselines; read_prometheus_baselines('https:/example.org')"` raises `httpx2.InvalidURL`: `URL has a scheme but no host: URL('https:/example.org/api/v1/query')`. The function is at `src/devops_cli/roadmap/job_grade_report.py:1267-1274`, and `PrometheusClient` catches only `httpx2.HTTPError` at `src/devops_cli/prometheus/client.py:216`.
  - `uv run python -c "from devops_cli.k8s.logql import query_loki_metrics; query_loki_metrics(['up'], 'https:/example.org')"` raises the same `httpx2.InvalidURL` with `URL('https:/example.org/loki/api/v1/query')`. `funnel_report` reaches it through `read_loki_funnel_totals` (`src/devops_cli/roadmap/job_funnel.py:887`), and `query_loki_metrics` builds the target at `src/devops_cli/k8s/logql.py:528` with only the `HTTPError` catch at `:538`. The command `devops roadmap eval funnel --since 2026-12-29 --loki-url https:/example.org` also reads GitHub first, so this checkout without a GitHub login stops at the GitHub login before the Loki read; the source path and the direct probe show the same `InvalidURL`.
- Three of the five unrun option commands reproduce the `UNEXPECTED_ERROR` directly on this branch:
  - `uv run devops roadmap step outcome-fit --repo octo/repo --loki-url https:/example.org` exits 1 with `UNEXPECTED_ERROR: URL has a scheme but no host: URL('https:/example.org/loki/api/v1/query')`.
  - `uv run devops roadmap step usage-errors --repo octo/repo --loki-url https:/example.org` exits 1 with `UNEXPECTED_ERROR: URL has a scheme but no host: URL('https:/example.org/loki/api/v1/query_range')`.
  - `uv run devops ai gateway rollup --day 2026-10-24 --prometheus-url https:/example.org --store-endpoint https://store.example.com` exits 1 with `UNEXPECTED_ERROR: URL has a scheme but no host: URL('https:/example.org/api/v1/query')`.
- The other two unrun option sites pass their value to the same clients with no earlier check: `grade_check_cmd` passes `--loki-url` to `run_grade_check` (`src/devops_cli/commands/roadmap_step_grade_check.py:79`), which calls `fetch_daily_snapshots` and `query_loki_metrics` (`src/devops_cli/roadmap/steps/grade_check.py:635`, `:536`); it passes `--prometheus-url` to `_read_daily_baselines` (`src/devops_cli/roadmap/steps/grade_check.py:661-667`), which calls `read_prometheus_daily_baselines` (`src/devops_cli/roadmap/job_grade_report.py:1286`). Its first read is GitHub, so a live command needs a GitHub login; the client paths and the direct probes above show the same `InvalidURL`.
- The shared check reproduces both gaps at `src/devops_cli/http/urls.py:143-152`: `service_base_url("http://example.com:abc", "--gateway-url")` and `service_base_url("http://example.com:99999", "--gateway-url")` return the input unchanged, and `service_base_url("http://[2001:db8::1", "--gateway-url")` raises the bare `ValueError: Invalid IPv6 URL`. `urlsplit` raises `Invalid IPv6 URL` for the open bracket and `parts.port` raises `ValueError` for `abc` and `99999`.
- The set that #12128 names is nine service URL option sites across eight commands (count 9): the two run options and the five options that were not run. The probe `rg -n 'Option\("--(loki|prometheus)-url"' src/devops_cli/commands/roadmap_eval_funnel.py src/devops_cli/commands/roadmap_eval_grades.py src/devops_cli/commands/roadmap_step_grade_check.py src/devops_cli/commands/roadmap_step_outcome_fit.py src/devops_cli/commands/roadmap_step_usage_errors.py src/devops_cli/commands/ai_gateway.py` returns 8 definitions: the 7 named sites and the existing `--loki-url` of `devops roadmap eval grades` at `src/devops_cli/commands/roadmap_eval_grades.py:85`, which already calls `service_base_url` at `:120`. The probe `rg -n "service_base_url\("` over the same six modules returns only that call and the two calls of #12127 in `ai_gateway.py` at `:132` and `:434`. No named site has the check today.
- One pull request; no live system read is needed.

## Existing Tool Considered

The alternatives check of 2026-12-30 in the body of #12128 records verdict `none` and names no tool. No open, maintained library names the CLI option in a URL input error or raises the project's `ConfigurationError`. The change extends the existing `service_base_url` helper in `src/devops_cli/http/urls.py` by about ten lines and wires it at the nine option sites. Cost: about 1,200 tokens to build, about 300 tokens to keep and fix, and less than one hour of elapsed time. Internal code deleted: none.
