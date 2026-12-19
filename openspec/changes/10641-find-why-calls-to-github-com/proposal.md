# Proposal: #10641

## Why

On 2026-12-18 and 2026-12-19 calls to github.com from the host and from cluster Jobs failed at random: `rag-ingest` `git ls-remote` exited 128, `project-review` hit a 120 s timeout, `devops roadmap inbox --kind stalled` returned HTTP 503 and ran past 110 s, an `infra_plan` clone timed out after 5 minutes, and a `git pull` from the host failed (#10641). The failures hide real state and make agents misread alerts; no check separates an exhausted installation core budget from a DNS, TCP, TLS or HTTP failure on the host or in a Job pod.

## What Changes

- Add `devops gh diagnose` with `--probe-only` and `--dry-run` to `src/devops_cli/commands/gh.py`, backed by a new `src/devops_cli/github/diagnose.py` module. The command and its output are observable behavior, so the change carries a spec delta for the new capability `github-diagnose`.
- The default mode calls `GET /rate_limit` through the GitHub session and prints `auth=session core.limit=<limit> core.remaining=<remaining>` with exit 0. When `resources.core.remaining` is 0 it prints `auth=session rate_limit_exhausted` and exits 1. When GitHub raises `GitHubRateLimitError` it prints `auth=session github_status=<status>` and exits 1; `<status>` comes from the error details, or `none` when absent.
- `--probe-only` runs without a GitHub token, reads no GitHub credential variable and opens no GitHub session. It prints `auth=none`, probes github.com once in order DNS, TCP, TLS and HTTP with no retry, prints `phase=ok` and exits 0 on success, or prints `phase=<dns|tcp|tls|http>` and exits 1 at the first failed phase.
- `--dry-run` lists the one budget request or the phase probe that the mode would make and makes no DNS lookup, connection or HTTP request.
- Add help strings in `src/devops_cli/lang/en/help.py` and regenerate the command documentation with `uv run devops docs generate`. The change fits one pull request.

## Capabilities

### New Capabilities

- `github-diagnose`: diagnosis of calls to github.com through the GitHub core rate budget and the failing DNS, TCP, TLS or HTTP phase from a process with no GitHub credential.

### Modified Capabilities

None.

## Impact

- Source: `src/devops_cli/github/diagnose.py` (new), `src/devops_cli/commands/gh.py`, `src/devops_cli/lang/en/help.py`.
- Tests: `tests/github/test_diagnose.py` (new), `tests/commands/test_gh_diagnose.py` (new), and optional TCP/TLS error injection in `tests/support/fakes/dial.py`.
- Documents: generated `docs/commands/gh.md` and `docs/CLI_REFERENCE.md`.
- No new dependency, setting, metric, alert or manifest. `devops gh rate-limit` stays because it displays all REST and GraphQL quotas. No retry loop is added to any call.

## Feasibility

**Premise verdict:** holds

- `uv run devops gh --help` lists `api`, `rate-limit`, `status`, `app-token`, `app-suspend`, `app-unsuspend` and `metrics`, and no `diagnose`. `uv run devops gh rate-limit --help` offers only `--format` and `--dry-run`; that command prints quotas (`src/devops_cli/commands/gh.py:1683`) and does not exit 1 on exhaustion or probe network phases.
- `GitHubSession.rest` sends a REST request (`src/devops_cli/github/session.py:97`). `require_token` already calls `session.rest("GET", "/rate_limit")` and states that the endpoint costs no quota and works for a user token and an App installation token (`src/devops_cli/tf/converge.py:797-801`). `tests/github/test_github_session.py:197` proves `GET /rate_limit` is not paced.
- `_rate_limit_error` raises `GitHubRateLimitError` with the HTTP status in `details["status"]` (`src/devops_cli/github/error_classifier.py:172`), and `GitHubRateLimitError` keeps the details (`src/devops_cli/exceptions/git.py:267`).
- The phase edges already exist: `vet_addresses` resolves and vets public addresses (`src/devops_cli/http/egress.py:184`), `VettingBackend.connect_tcp` dials a vetted address (`src/devops_cli/http/egress.py:214`), and `http_client` builds the one HTTP client (`src/devops_cli/http/entry.py:75`). Tests fake DNS, dial/TLS and HTTP above those edges (`tests/support/fakes/dns.py`, `tests/support/fakes/dial.py`, `tests/support/fakes/http.py`).
- Agent containers hold no GitHub credential (`CONTEXT.md:154`, `docs/adr/0061-agent-containers-hold-no-github-credential.md`). The agent `--phase` refuses a GitHub token, so the pod probe must print `auth=none` and open no session.
- The issue is open, no merged change names `devops gh diagnose` (`git grep -n "devops gh diagnose" -- src tests openspec/specs` prints no line), and one pull request is enough. No dependency.

Sample source: https://docs.github.com/en/rest/rate-limit/rate-limit#get-rate-limit-status-for-the-authenticated-user

## Existing Tool Considered

`prometheus/blackbox_exporter` (`https://github.com/prometheus/blackbox_exporter`, Apache-2.0, last activity 2026-12-17) covers an external probe of github.com over HTTP, HTTPS, DNS and TCP and alerts on `probe_success`; it has no probe from inside a cluster Job pod, no GitHub rate-budget check and no hop-by-hop trace. This change adopts it for the external probe and builds only the two gaps it lacks. Cost to build and test the built parts: about 5,000 tokens; to keep and fix them: about 500 tokens each month; elapsed time: about 1 day. Internal code deleted: none. `devops gh rate-limit` stays because it displays all REST and GraphQL quotas; `src/devops_cli/commands/gh.py:1683` does not fail on core exhaustion or probe phases.
