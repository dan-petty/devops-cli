# Design

## Context

See `proposal.md` - Why. The three commands named in #12059 take an optional service URL:

- `status_cmd` takes `--gateway-url` at `src/devops_cli/commands/ai_gateway.py:114` and passes it to `GatewayRouter.probe_gateway` at `:153`. Its dry-run branch starts at `:135`.
- `probe_backend_cmd` takes `--backend-url` at `src/devops_cli/commands/ai_gateway.py:418` and passes it to `GatewayRouter.probe_backend` at `:453`. Its dry-run branch starts at `:430`.
- `grades_cmd` takes `--loki-url` at `src/devops_cli/commands/roadmap_eval_grades.py:84` and resolves it with `resolve_loki_url` at `:120`. Its dry-run branch starts at `:122`.

`service_base_url(base_url, setting_name)` in `src/devops_cli/http/urls.py:116-135` already parses the URL, requires the `http` or `https` scheme and a host, and raises `ConfigurationError` with the message `Invalid {setting_name} '{base_url}': must have http or https scheme and host` and the detail `{"key": setting_name}`. The error class maps to error code `CONFIGURATION_ERROR` and exit status 1 (`src/devops_cli/exceptions/config.py:10-26`).

The request handlers that the new `httpx2.InvalidURL` escapes catch only `HTTPError`: `_probe_gateway_http` at `src/devops_cli/ai/gateway.py:475`, `_probe_backend_http` at `:749`, and `query_loki_metrics` at `src/devops_cli/k8s/logql.py:538`. The other catches named in the issue are `src/devops_cli/ai/gateway.py:768`, `src/devops_cli/ai/pool_load.py:57` and `src/devops_cli/sandbox/probe.py:309`; the issue finds no command that reaches them with such a URL.

## Goals / Non-Goals

**Goals:**

- Refuse an invalid `--gateway-url`, `--backend-url` or `--loki-url` before the dry-run plan and before any HTTP request.
- Use the existing `service_base_url` check with the option name as the setting name, so the error names the option and states the host requirement.
- Keep the current request path, output and exit status for a URL with an `http` or `https` scheme and a host.

**Non-Goals:**

- Change the request-site `except` clauses in `ai/gateway.py`, `k8s/logql.py`, `ai/pool_load.py` or `sandbox/probe.py`.
- Validate options of commands that #12059 does not name.
- Change configuration loading or the existing URL checks of `gateway_url` and `loki.url`.

## Decisions

### D1: Validate at the option handling of each of the three commands

At the top of each command function, before the dry-run branch and before `load_settings` or a request, call `service_base_url(value, setting_name)` when the option is not `None`:

- `status_cmd`: `service_base_url(gateway_url, "--gateway-url")`
- `probe_backend_cmd`: `service_base_url(backend_url, "--backend-url")`
- `grades_cmd`: `service_base_url(loki_url, "--loki-url")`

Import `service_base_url` from `devops_cli.http.urls` in `src/devops_cli/commands/ai_gateway.py`, beside the other HTTP imports, and in `src/devops_cli/commands/roadmap_eval_grades.py`. Do not assign the return value. `service_base_url` also strips a trailing slash and lowercases the scheme, and the issue requires the current behavior for a hosted URL; discarding the result keeps the URL text and the request path as today.

Use `is not None`, not a truthiness check, so an explicitly empty option is refused as a missing host instead of silently falling back to the configured URL. The check runs before the dry-run branch, so a dry run with an invalid option also reports the input error.

### D2: Reuse the shared check and add no second host check

`service_base_url` is the one place in the codebase that checks a service URL for the `http` or `https` scheme and a host and names the setting in the error. The three commands call it directly and add no local `urlsplit` check, no second message and no `except httpx2.InvalidURL`. The message for a missing host is therefore exactly `Invalid --gateway-url 'https:/example.org': must have http or https scheme and host`, with the matching option name in the other two commands.

### D3: Leave the request handlers and other callers unchanged

The fix sits at the option boundary, so `_probe_gateway_http`, `_probe_backend_http`, `query_loki_metrics` and the other request sites keep their `HTTPError` handling. A hosted URL with an answer or a connection error follows the same path as today.

## Rejected alternatives

- **Add `httpx2.InvalidURL` to each request `except` clause.** At `src/devops_cli/ai/gateway.py:475` the handler returns `(False, 0, str(exc))`, which makes `devops ai gateway status` print `Healthy: False` and exit 0 for a missing host, not the required input error. At `:749` `devops ai gateway probe-backend` likewise returns `Healthy: False` and exits 0. At `src/devops_cli/k8s/logql.py:538` the handler wraps the error with `service_error("Loki", exc, setting="loki.url")`, which names the setting and not `--loki-url`. Repeating the clause at each site also misses the requirement that one shared check name the option.
- **Change `service_base_url` or add a new shared host check.** `service_base_url` already refuses a URL without the `http` or `https` scheme and a host and names the setting (`src/devops_cli/http/urls.py:129-132`). A new check duplicates its validation and message.
- **Validate inside `GatewayRouter.probe_gateway`, `GatewayRouter.probe_backend` or `resolve_loki_url`.** Those functions serve callers outside the three commands of #12059: `resolve_loki_url` is called by `roadmap_eval_funnel` at `src/devops_cli/commands/roadmap_eval_funnel.py:73` and by the k8s log commands. Validation there changes those callers and cannot name a CLI option that the function does not receive. The option check belongs at the option handling of the three commands.

## Risks / Trade-offs

- A non-HTTP scheme such as `k8s://` is also refused by `service_base_url`, not only a missing host. This matches the existing requirement "A service URL that is not HTTP stops the command before a request" and the shared check; the change accepts this wider refusal for the three options.
- An explicit empty option is refused instead of falling back to the configured URL. It is an input error with the same message, as the check requires a host.
- A direct library caller of `GatewayRouter.probe_gateway`, `GatewayRouter.probe_backend` or `query_loki_metrics` still gets the old `InvalidURL` escape. The issue finds no command that reaches those sites with such a URL, and this change stays at the command options.

## Open Questions

None.
