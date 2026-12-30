# Tasks

## 1. Validate the gateway service URL options before the request

Kind: behavior. Reads: `src/devops_cli/commands/ai_gateway.py`, `src/devops_cli/http/urls.py`, `src/devops_cli/ai/gateway.py`, `tests/commands/test_ai_cmd.py`. Changes: `tests/commands/test_ai_cmd.py`, `src/devops_cli/commands/ai_gateway.py`.

- [ ] 1.1 Write the failing CLI tests first in `tests/commands/test_ai_cmd.py`. Use the shared `cli` fixture and the `web` fake. For `devops ai gateway status --gateway-url https:/example.org` and `devops ai gateway probe-backend ollama --backend-url https:/example.org`, assert exit status 1, output contains `Invalid --gateway-url` or `Invalid --backend-url` with `must have http or https scheme and host`, output contains no `UNEXPECTED_ERROR`, and `web.sent == []`. Add the hosted-URL regression test: `devops ai gateway status --gateway-url https://example.org` with a 200 fake answer records a request and prints no `Invalid --gateway-url`. Add the unreachable-host regression test: `devops ai gateway status --gateway-url http://example.com` with `web.refuse("http://example.com/health/readiness")` records a request and prints no `Invalid --gateway-url`. On the base, the two missing-host tests fail with `UNEXPECTED_ERROR`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_ai_cmd.py` (fails before 1.2, passes after)
- [ ] 1.2 In `src/devops_cli/commands/ai_gateway.py`, import `service_base_url` from `devops_cli.http.urls`. At the start of `status_cmd` and `probe_backend_cmd`, before the dry-run branch, call `service_base_url(gateway_url, "--gateway-url")` when `gateway_url is not None`, and `service_base_url(backend_url, "--backend-url")` when `backend_url is not None`. Discard the return value so a hosted URL keeps the current text and request path. Do not add `httpx2.InvalidURL` to the request catches in `src/devops_cli/ai/gateway.py` and do not add a second host check.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_ai_cmd.py`
  - Verification: `$ uv run ruff check src/devops_cli/commands/ai_gateway.py tests/commands/test_ai_cmd.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/ai_gateway.py`

## 2. Validate the Loki option of eval grades before the request

Kind: behavior. Reads: `src/devops_cli/commands/roadmap_eval_grades.py`, `src/devops_cli/k8s/logql.py`, `src/devops_cli/http/urls.py`, `tests/commands/test_roadmap_eval_grades.py`. Changes: `tests/commands/test_roadmap_eval_grades.py`, `src/devops_cli/commands/roadmap_eval_grades.py`.

- [ ] 2.1 Write the failing CLI test first in `tests/commands/test_roadmap_eval_grades.py`. Use the shared `cli` fixture and the `web` fake. Run `devops roadmap eval grades --loki-url https:/example.org` and assert exit status 1, output contains `Invalid --loki-url` and `must have http or https scheme and host`, output contains no `UNEXPECTED_ERROR`, and `web.sent == []`. On the base, the test fails with `UNEXPECTED_ERROR`. Keep the existing hosted-URL test that passes `--loki-url` to the queries as the regression guard.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_eval_grades.py` (fails before 2.2, passes after)
- [ ] 2.2 In `src/devops_cli/commands/roadmap_eval_grades.py`, call `service_base_url(loki_url, "--loki-url")` at the start of `grades_cmd` when `loki_url is not None`, before `resolve_loki_url` and before the dry-run branch. Import `service_base_url` from `devops_cli.http.urls`. Discard the return value so a hosted URL keeps the current text and request path. Do not change `resolve_loki_url`, `query_loki_metrics` or the request error handler in `src/devops_cli/k8s/logql.py`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_eval_grades.py`
  - Verification: `$ uv run ruff check src/devops_cli/commands/roadmap_eval_grades.py tests/commands/test_roadmap_eval_grades.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/roadmap_eval_grades.py`

## 3. Pin the shared URL check and run integration checks

Kind: other. Reads: `src/devops_cli/http/urls.py`, `src/devops_cli/commands/ai_gateway.py`, `src/devops_cli/commands/roadmap_eval_grades.py`. Changes: `tests/http/test_urls.py`.

- [ ] 3.1 Add the shared-check test in `tests/http/test_urls.py`. Call `service_base_url("https:/example.org", "--gateway-url")` and assert it raises `ConfigurationError` with exit status 1, error code `CONFIGURATION_ERROR`, detail key `--gateway-url`, and message containing `Invalid --gateway-url` and `must have http or https scheme and host`.
  - Verification: `$ uv run pytest -n 4 tests/http/test_urls.py`
- [ ] 3.2 Confirm that the three commands still use only the shared check and that the request handlers gained no `InvalidURL` clause.
  - Verification: `$ ! git grep -n "httpx2.InvalidURL" src/devops_cli/commands/ai_gateway.py src/devops_cli/commands/roadmap_eval_grades.py src/devops_cli/ai/gateway.py src/devops_cli/k8s/logql.py`
- [ ] 3.3 Regenerate the command documentation from the command definitions; no option or help text changes, so the generated pages stay the same.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`
- [ ] 3.4 Run the targeted tests together and the static checks of the changed files.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_ai_cmd.py tests/commands/test_roadmap_eval_grades.py tests/http/test_urls.py`
  - Verification: `$ uv run ruff check src/devops_cli/commands/ai_gateway.py src/devops_cli/commands/roadmap_eval_grades.py tests/commands/test_ai_cmd.py tests/commands/test_roadmap_eval_grades.py tests/http/test_urls.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/ai_gateway.py src/devops_cli/commands/roadmap_eval_grades.py`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12059-name-the-setting-when-a-service` after every task is ticked and the checks pass.
- Pending an agent: run `uv run devops ai gateway status --gateway-url https:/example.org`, `uv run devops ai gateway probe-backend ollama --backend-url https:/example.org` and `uv run devops roadmap eval grades --loki-url https:/example.org`, and post one comment on #12059 that each command exits 1 with an error naming its option and with no `UNEXPECTED_ERROR`.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
