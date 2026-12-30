# Proposal: #12059

## Why

`httpx2` 2.18.4 raises `httpx2.InvalidURL` for a URL that has a scheme and no host, such as `https:/example.org`, and `httpx2.InvalidURL` is not a subclass of `httpx2.HTTPError`. The request error handlers of `devops ai gateway status`, `devops ai gateway probe-backend` and `devops roadmap eval grades` catch only `HTTPError`, so each command ends with `UNEXPECTED_ERROR` and exit status 1 in place of an input error that names its option. The option values of these commands do not pass the service URL check that the configuration values already pass.

## What Changes

- Validate the service URL option at the option handling of the three commands named in #12059, before the dry-run plan and before any HTTP request:
  - `--gateway-url` in `devops ai gateway status`
  - `--backend-url` in `devops ai gateway probe-backend`
  - `--loki-url` in `devops roadmap eval grades`
- Each command calls the existing `service_base_url` check in `src/devops_cli/http/urls.py` with its option name. A refused value raises `ConfigurationError`, which exits with status 1 and prints `Invalid <option> '<value>': must have http or https scheme and host`, with no `UNEXPECTED_ERROR`. The change adds no second host check and no new request-site `except` for `httpx2.InvalidURL`.
- A URL that has the `http` or `https` scheme and a host passes the check and keeps the current request behavior. The check result is not assigned back to the option, so the URL text and the request path stay as today, including a connection error from a host that does not answer.
- This changes the exit status, output and request count that a person observes in the three commands, so the change has a spec delta in the existing `configured-service-urls` capability.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `configured-service-urls`: the three commands validate their service URL option with the shared service URL check before a request, refuse a value without the `http` or `https` scheme and a host with an input error that names the option, and keep the current request behavior for a hosted URL.

## Impact

- Changed source: `src/devops_cli/commands/ai_gateway.py`, `src/devops_cli/commands/roadmap_eval_grades.py`.
- Tests: `tests/commands/test_ai_cmd.py`, `tests/commands/test_roadmap_eval_grades.py`, `tests/http/test_urls.py`.
- No change to `src/devops_cli/http/urls.py`, `src/devops_cli/ai/gateway.py`, `src/devops_cli/k8s/logql.py`, `src/devops_cli/ai/pool_load.py` or `src/devops_cli/sandbox/probe.py`.
- No new dependency, setting, manifest, network egress or generated document change.

## Feasibility

**Premise verdict:** holds

- This checkout runs `httpx2` 2.18.4, the version that `uv.lock` pins (`uv.lock:1547-1559`). The probe `uv run python -c "import httpx2; print(httpx2.__version__); print(issubclass(httpx2.InvalidURL, httpx2.HTTPError))"` prints `2.18.4` and `False`.
- The three failures reproduce on this branch at `6682382`:
  - `uv run devops ai gateway status --gateway-url https:/example.org` prints `UNEXPECTED_ERROR: URL has a scheme but no host: URL('https:/example.org/health/readiness')` and exits 1.
  - `uv run devops ai gateway probe-backend ollama --backend-url https:/example.org` prints `UNEXPECTED_ERROR: URL has a scheme but no host: URL('https:/example.org/health')` and exits 1.
  - `uv run devops roadmap eval grades --loki-url https:/example.org` prints `UNEXPECTED_ERROR: URL has a scheme but no host: URL('https:/example.org/loki/api/v1/query')` and exits 1.
- The shared check already exists at `src/devops_cli/http/urls.py:116`. It refuses a URL that does not have the `http` or `https` scheme and a host at `src/devops_cli/http/urls.py:129-132` with `ConfigurationError`, error code `CONFIGURATION_ERROR` and exit status 1. The probe `uv run python -c "from devops_cli.http.urls import service_base_url; service_base_url('https:/example.org', '--gateway-url')"` raises `ConfigurationError: Invalid --gateway-url 'https:/example.org': must have http or https scheme and host`.
- The config values of `ai.gateway_url` and `loki.url` use `HttpUrlStr` (`src/devops_cli/config/settings.py:1294`, `:737`), which validates the URL at settings load (`src/devops_cli/config/settings.py:361-371`). The command options have no such check before their request: the catches that the new `InvalidURL` escapes are at `src/devops_cli/ai/gateway.py:475`, `:749` and `src/devops_cli/k8s/logql.py:538`.
- The set that #12059 names is the three commands above (count 3). The probe `rg -n 'def status_cmd|def probe_backend_cmd|def grades_cmd' src/devops_cli/commands/ai_gateway.py src/devops_cli/commands/roadmap_eval_grades.py` returns those 3 definitions at `src/devops_cli/commands/ai_gateway.py:111`, `:411` and `src/devops_cli/commands/roadmap_eval_grades.py:78`.
- One pull request; no live system read is needed.

## Existing Tool Considered

The alternatives check of 2026-12-28 in the body of #12059 records verdict none and names no tool. No open, maintained library covers a CLI option host check that names the option in its input error. The change reuses the existing `service_base_url` check in `src/devops_cli/http/urls.py` and adds only the option wiring at the three commands. Cost: about 1,000 tokens to build, about 300 tokens to keep and fix, and less than one hour of elapsed time. Internal code deleted: none.
