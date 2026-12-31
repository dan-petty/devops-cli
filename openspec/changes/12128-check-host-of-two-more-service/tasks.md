# Tasks

## 1. Harden the shared service URL check

Kind: behavior. Reads: `src/devops_cli/http/urls.py`, `src/devops_cli/exceptions/config.py`, `tests/http/test_urls.py`. Changes: `tests/http/test_urls.py`, `src/devops_cli/http/urls.py`.

- [ ] 1.1 Write the failing shared-check tests first in `tests/http/test_urls.py`. Add a parametrized test for `http://example.com:abc` and `http://example.com:99999` and a test for `http://[2001:db8::1`. Each calls `service_base_url(value, "--gateway-url")` and asserts that it raises `ConfigurationError` with exit status 1, error code `CONFIGURATION_ERROR`, detail key `--gateway-url`, and a message that contains `Invalid --gateway-url`. Add a hosted-URL test that `service_base_url("https://example.org:3100/base/", "--loki-url")` returns `https://example.org:3100/base`. Run this test file before 1.2 and confirm the invalid-port and open-bracket tests fail on the base, where the ports pass unchanged and the open bracket raises `ValueError`.
  - Verification: `$ uv run pytest -n 4 tests/http/test_urls.py`
- [ ] 1.2 In `src/devops_cli/http/urls.py`, change `service_base_url` as design D2 describes. Wrap `urllib.parse.urlsplit(clean)`, `parts.scheme.lower()`, `parts.hostname` and `_ = parts.port` in a `try` block that catches `ValueError` and raises `ConfigurationError` with key `setting_name`, exit status 1, message `Invalid {setting_name} '{base_url}': must have http or https scheme, host and valid port`, and `from exc`. Keep the existing missing-host branch and message outside the `try`, because `ConfigurationError` inherits from `ValueError`. Do not add a second URL parser.
  - Verification: `$ uv run pytest -n 4 tests/http/test_urls.py`
  - Verification: `$ uv run ruff check src/devops_cli/http/urls.py tests/http/test_urls.py`
  - Verification: `$ uv run mypy src/devops_cli/http/urls.py`

## 2. Refuse a no-host Loki URL in eval funnel

Kind: behavior. Reads: `src/devops_cli/commands/roadmap_eval_funnel.py`, `src/devops_cli/http/urls.py`, `tests/commands/test_roadmap_eval_funnel.py`. Changes: `tests/commands/test_roadmap_eval_funnel.py`, `src/devops_cli/commands/roadmap_eval_funnel.py`.

- [ ] 2.1 Write the failing CLI test first in `tests/commands/test_roadmap_eval_funnel.py`. Use the shared `cli` fixture and the `github_api` fixture, call `hold_graphql_quota()` and `_serve_items(github_api, [])`, then run `devops roadmap eval funnel --since 2026-11-01 --repo example/app --loki-url https:/example.org`. Assert exit status 1, output contains `Invalid --loki-url` and `must have http or https scheme and host`, output contains no `UNEXPECTED_ERROR`, and `github_api.requested == []`. Run it before 2.2 and confirm it fails on the base, where the command reads GitHub and then reaches the Loki client with the no-host URL.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_eval_funnel.py`
- [ ] 2.2 In `src/devops_cli/commands/roadmap_eval_funnel.py`, import `service_base_url` from `devops_cli.http.urls` at module level. At the start of `funnel_cmd`, after the local imports and before `parse_since`, `resolve_funnel_repos` and `resolve_loki_url`, call `service_base_url(loki_url, "--loki-url")` when `loki_url is not None`. Discard the return value. Add no `httpx2.InvalidURL` clause to the request sites.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_eval_funnel.py`
  - Verification: `$ uv run ruff check src/devops_cli/commands/roadmap_eval_funnel.py tests/commands/test_roadmap_eval_funnel.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/roadmap_eval_funnel.py`

## 3. Refuse a no-host Prometheus URL in eval grades

Kind: behavior. Reads: `src/devops_cli/commands/roadmap_eval_grades.py`, `src/devops_cli/http/urls.py`, `tests/commands/test_roadmap_eval_grades.py`. Changes: `tests/commands/test_roadmap_eval_grades.py`, `src/devops_cli/commands/roadmap_eval_grades.py`.

- [ ] 3.1 Write the failing CLI test first in `tests/commands/test_roadmap_eval_grades.py`. Use the shared `cli` fixture, the `web` fixture and `serve_grade_replies(web)`, then run `devops roadmap eval grades --loki-url http://loki.test:3100 --prometheus-url https:/example.org`. Assert exit status 1, output contains `Invalid --prometheus-url` and `must have http or https scheme and host`, output contains no `UNEXPECTED_ERROR`, and `web.sent == []`. Run it before 3.2 and confirm it fails on the base, where the answered Loki queries are followed by `read_prometheus_baselines` and an `UNEXPECTED_ERROR`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_eval_grades.py`
- [ ] 3.2 In `src/devops_cli/commands/roadmap_eval_grades.py`, beside the existing `service_base_url(loki_url, "--loki-url")` call at the start of `grades_cmd`, add `if prometheus_url is not None: service_base_url(prometheus_url, "--prometheus-url")` before `resolve_format`, `resolve_loki_url` and the dry-run branch. Discard the return value. Keep the existing `--loki-url` check unchanged.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_eval_grades.py`
  - Verification: `$ uv run ruff check src/devops_cli/commands/roadmap_eval_grades.py tests/commands/test_roadmap_eval_grades.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/roadmap_eval_grades.py`

## 4. Refuse no-host URLs in roadmap step grade-check

Kind: behavior. Reads: `src/devops_cli/commands/roadmap_step_grade_check.py`, `src/devops_cli/http/urls.py`, `tests/commands/test_roadmap_step_grade_check.py`. Changes: `tests/commands/test_roadmap_step_grade_check.py`, `src/devops_cli/commands/roadmap_step_grade_check.py`.

- [ ] 4.1 Write the failing CLI tests first in `tests/commands/test_roadmap_step_grade_check.py`. Use the shared `cli` fixture and the `web` fixture. For `devops roadmap step grade-check --repo example/project --loki-url https:/example.org`, assert exit status 1, output contains `Invalid --loki-url` and `must have http or https scheme and host`, output contains no `UNEXPECTED_ERROR`, and `web.sent == []`. For `devops roadmap step grade-check --repo example/project --loki-url http://loki.test:3100 --prometheus-url https:/example.org`, serve an empty successful Loki vector response for the Loki paths on `web` (import `httpx2` in the test module), then assert exit status 1, output contains `Invalid --prometheus-url` and `must have http or https scheme and host`, output contains no `UNEXPECTED_ERROR`, and `web.sent == []`. Run the tests before 4.2 and confirm each fails on the base, where the no-host URL reaches the Loki or Prometheus client and ends with `UNEXPECTED_ERROR`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_grade_check.py`
- [ ] 4.2 In `src/devops_cli/commands/roadmap_step_grade_check.py`, import `service_base_url` from `devops_cli.http.urls` at module level. In `grade_check_cmd`, after the `dry_run and confirm` guard and before `_repositories`, call `service_base_url(loki_url, "--loki-url")` when `loki_url is not None`, and `service_base_url(prometheus_url, "--prometheus-url")` when `prometheus_url is not None`. Discard the return values.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_grade_check.py`
  - Verification: `$ uv run ruff check src/devops_cli/commands/roadmap_step_grade_check.py tests/commands/test_roadmap_step_grade_check.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/roadmap_step_grade_check.py`

## 5. Refuse a no-host Loki URL in roadmap step outcome-fit

Kind: behavior. Reads: `src/devops_cli/commands/roadmap_step_outcome_fit.py`, `src/devops_cli/http/urls.py`, `tests/commands/test_roadmap_step_usage_errors.py`. Changes: new `tests/commands/test_roadmap_step_outcome_fit.py`, `src/devops_cli/commands/roadmap_step_outcome_fit.py`.

- [ ] 5.1 Create `tests/commands/test_roadmap_step_outcome_fit.py` with the failing CLI test first. Use the shared `cli` fixture and the `web` fixture, then run `devops roadmap step outcome-fit --repo example/project --loki-url https:/example.org`. Assert exit status 1, output contains `Invalid --loki-url` and `must have http or https scheme and host`, output contains no `UNEXPECTED_ERROR`, and `web.sent == []`. Run it before 5.2 and confirm it fails on the base with `UNEXPECTED_ERROR: URL has a scheme but no host`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_outcome_fit.py`
- [ ] 5.2 In `src/devops_cli/commands/roadmap_step_outcome_fit.py`, import `service_base_url` from `devops_cli.http.urls` at module level. In `outcome_fit_cmd`, after the `dry_run and confirm` guard and before `_repositories`, call `service_base_url(loki_url, "--loki-url")` when `loki_url is not None`. Discard the return value.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_outcome_fit.py`
  - Verification: `$ uv run ruff check src/devops_cli/commands/roadmap_step_outcome_fit.py tests/commands/test_roadmap_step_outcome_fit.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/roadmap_step_outcome_fit.py`

## 6. Refuse a no-host Loki URL in roadmap step usage-errors

Kind: behavior. Reads: `src/devops_cli/commands/roadmap_step_usage_errors.py`, `src/devops_cli/http/urls.py`, `tests/commands/test_roadmap_step_usage_errors.py`. Changes: `tests/commands/test_roadmap_step_usage_errors.py`, `src/devops_cli/commands/roadmap_step_usage_errors.py`.

- [ ] 6.1 Write the failing CLI test first in `tests/commands/test_roadmap_step_usage_errors.py`. Use the shared `cli` fixture and the `web` fixture, then run `devops roadmap step usage-errors --repo example/project --loki-url https:/example.org`. Assert exit status 1, output contains `Invalid --loki-url` and `must have http or https scheme and host`, output contains no `UNEXPECTED_ERROR`, and `web.sent == []`. Run it before 6.2 and confirm it fails on the base with `UNEXPECTED_ERROR: URL has a scheme but no host`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_usage_errors.py`
- [ ] 6.2 In `src/devops_cli/commands/roadmap_step_usage_errors.py`, import `service_base_url` from `devops_cli.http.urls` at module level. In `usage_errors_cmd`, after the `dry_run and confirm` guard and before `_repository`, call `service_base_url(loki_url, "--loki-url")` when `loki_url is not None`. Discard the return value.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_usage_errors.py`
  - Verification: `$ uv run ruff check src/devops_cli/commands/roadmap_step_usage_errors.py tests/commands/test_roadmap_step_usage_errors.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/roadmap_step_usage_errors.py`

## 7. Refuse a no-host Prometheus URL in ai gateway rollup

Kind: behavior. Reads: `src/devops_cli/commands/ai_gateway.py`, `src/devops_cli/http/urls.py`, `tests/monitoring/test_gateway_rollup.py`. Changes: `tests/monitoring/test_gateway_rollup.py`, `src/devops_cli/commands/ai_gateway.py`.

- [ ] 7.1 Write the failing CLI test first in `tests/monitoring/test_gateway_rollup.py`. Use the file's `CliRunner`, `app`, `web` and `store_client` fixtures, and invoke `ai gateway rollup --day 2026-10-24 --prometheus-url https:/example.org --store-endpoint https://store.example.com`. Assert exit status 1, output contains `Invalid --prometheus-url` and `must have http or https scheme and host`, output contains no `UNEXPECTED_ERROR`, `web.sent == []`, and `store_client.calls == []`. Run it before 7.2 and confirm it fails on the base with `UNEXPECTED_ERROR: URL has a scheme but no host`. Keep the existing hosted-URL rollup tests, `test_rollup_cli_json_output_returns_written_rows` and `test_rollup_cli_table_output_and_error_paths`, as the hosted-behavior guard.
  - Verification: `$ uv run pytest -n 4 tests/monitoring/test_gateway_rollup.py`
- [ ] 7.2 In `src/devops_cli/commands/ai_gateway.py`, at the start of `rollup_cmd` before `resolve_rollup_day` and `load_settings`, call `service_base_url(prometheus_url, "--prometheus-url")` when `prometheus_url is not None`. Discard the return value; `service_base_url` is already imported at module level. Do not change `prom_url` or the request paths.
  - Verification: `$ uv run pytest -n 4 tests/monitoring/test_gateway_rollup.py`
  - Verification: `$ uv run ruff check src/devops_cli/commands/ai_gateway.py tests/monitoring/test_gateway_rollup.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/ai_gateway.py`

## 8. Regenerate the command documentation

Kind: other. Reads: `src/devops_cli/commands/`. Changes: generated command documentation under `docs/` if any.

- [ ] 8.1 Regenerate the command pages because the seven commands gain the URL check, then confirm that no stale page remains. No option name or help text changes, so the generated pages can stay unchanged.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12128-check-host-of-two-more-service` after every task is ticked and the checks pass.
- Pending an agent: run `uv run devops roadmap eval funnel --since 2026-12-29 --loki-url https:/example.org`, `uv run devops roadmap eval grades --prometheus-url https:/example.org`, `uv run devops roadmap step grade-check --repo example/project --loki-url https:/example.org`, `uv run devops roadmap step grade-check --repo example/project --prometheus-url https:/example.org`, `uv run devops roadmap step outcome-fit --repo example/project --loki-url https:/example.org`, `uv run devops roadmap step usage-errors --repo example/project --loki-url https:/example.org`, `uv run devops ai gateway rollup --day 2026-10-24 --prometheus-url https:/example.org`, `uv run devops ai gateway status --gateway-url http://example.com:abc` and `uv run devops ai gateway status --gateway-url http://[2001:db8::1`, and post one comment on #12128 that each command exits 1 with an error naming its option, with no `UNEXPECTED_ERROR` and with no request sent.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
