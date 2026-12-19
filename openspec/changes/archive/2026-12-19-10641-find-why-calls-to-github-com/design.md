# Design

## Context

See `proposal.md` - Why. `devops gh rate-limit` already displays REST and GraphQL quotas through a `gh api rate_limit` child process (`src/devops_cli/commands/gh.py:1683`, `:1708`), but it has no failure exit for core exhaustion and no network phase probe. The GitHub session sends REST reads through `GitHubSession.rest` (`src/devops_cli/github/session.py:97`), and `require_token` already calls `session.rest("GET", "/rate_limit")` as a free call that works for a user token and an App installation token (`src/devops_cli/tf/converge.py:797-801`). `GET /rate_limit` does not wait on the quota ledger (`tests/github/test_github_session.py:197`). A rate-limit HTTP answer becomes `GitHubRateLimitError` with `details["status"]` (`src/devops_cli/github/error_classifier.py:172`, `src/devops_cli/exceptions/git.py:267`).

Sample source: https://docs.github.com/en/rest/rate-limit/rate-limit#get-rate-limit-status-for-the-authenticated-user

The HTTP egress seams separate DNS, TCP and HTTP: `vet_addresses` resolves and vets public addresses (`src/devops_cli/http/egress.py:184`), `VettingBackend.connect_tcp` dials a vetted address (`src/devops_cli/http/egress.py:214`), and `http_client` is the one entry point for an HTTP client (`src/devops_cli/http/entry.py:75`). Tests fake DNS, the dial/TLS of httpcore2 and the HTTP transport above those seams (`tests/support/fakes/dns.py`, `tests/support/fakes/dial.py`, `tests/support/fakes/http.py`). Agent containers hold no GitHub credential (`CONTEXT.md:154`, `docs/adr/0061-agent-containers-hold-no-github-credential.md`), so the pod path must not resolve an identity or read a token.

## Goals / Non-Goals

**Goals:**

- Add `devops gh diagnose` with `--probe-only` and `--dry-run`, backed by `src/devops_cli/github/diagnose.py`.
- Report the installation core budget and fail on an exhausted budget or a rate-limit rejection.
- Report the first failed phase of one DNS, TCP, TLS and HTTP attempt to github.com with no retry.
- Keep the probe path free of GitHub credential reads and GitHub sessions.
- Keep the output machine-readable through the tokens `auth=`, `core.limit=`, `core.remaining=`, `rate_limit_exhausted`, `github_status=` and `phase=`.

**Non-Goals:**

- Add a retry loop around GitHub, git or probe calls.
- Change `devops gh rate-limit`, the GitHub session retry rules, the git retry rules or the quota ledger.
- Deploy or configure `blackbox_exporter`, add an alert or metric, or trace each egress hop. The homelab monitoring stack owns the external `blackbox_exporter` probe and this repository holds no `blackbox_exporter` manifest.
- Add an MCP tool for the command.

## Decisions

### D1: Read the core budget through the GitHub session

`src/devops_cli/github/diagnose.py` gets a rate-budget read that takes the GitHub session and calls `session.rest("GET", "/rate_limit")`. It validates that `resources.core.limit` and `resources.core.remaining` are integers and returns a small dataclass; a missing or malformed value raises `GitHubOperationError`. The command imports and calls `get_github_session()` only in the default branch, prints one line with `write_stdout`, and uses the exit status the spec names:

- `auth=session core.limit=<limit> core.remaining=<remaining>` with exit 0;
- `auth=session rate_limit_exhausted` with exit 1 when `remaining <= 0`;
- `auth=session github_status=<status>` with exit 1 when `GitHubRateLimitError` reaches the command, where `<status>` is `error.details.get("status")` rendered as text or `none`.

`write_stdout` keeps the tokens plain, with no Rich prefix or color. The command does not add a retry loop; the session keeps its existing request behavior, and a rejection that reaches the command is reported as a failure. `devops gh rate-limit` stays as the full quota table with its existing `gh` child path.

### D2: Probe DNS, TCP, TLS and HTTP once each in order

The probe path lives in `src/devops_cli/github/diagnose.py` and imports no session or identity module. It uses the constant `CONST_GITHUB_HOST` (`github.com`) and `https://github.com/` from the existing constants. Each phase runs once; the probe stops at the first failure and returns its phase name:

1. DNS: `anyio.run(avet_addresses, host, 443, EgressLevel.PUBLIC, DEFAULT_DNS_TIMEOUT_SECONDS)` resolves and vets the answer. A failure, timeout or SSRF refusal gives `dns`. The async resolver gives the sync command a bounded lookup; the sync `vet_addresses` docstring states a sync lookup has no timeout (`src/devops_cli/http/egress.py:88`).
2. TCP: `VettingBackend(EgressLevel.PUBLIC).connect_tcp(addresses[0], 443, timeout=DEFAULT_GH_SESSION_CONNECT_TIMEOUT_SECONDS)` dials only the first vetted address. The dial is one attempt; a failure gives `tcp`. The vetted IP literal makes no second DNS lookup in the resolver fake or the real resolver.
3. TLS: `stream.start_tls(httpx2.create_ssl_context(verify=True), server_hostname=host, timeout=DEFAULT_GH_SESSION_CONNECT_TIMEOUT_SECONDS)` performs one verified handshake. `ssl.SSLError` or another handshake failure gives `tls`; the stream is closed in all paths.
4. HTTP: one `http_client(EgressLevel.PUBLIC, timeout=httpx2.Timeout(connect=..., read=..., write=..., pool=DEFAULT_POOL_TIMEOUT_SECONDS), follow_redirects=False)` GET of `https://github.com/` with `request_headers()`. It makes one request with no retry policy. An HTTP status of 400 or more, a timeout or a transport error gives `http`; a status below 400 gives `ok`. Redirects are not followed, so one probe makes one HTTP request.

The success line is `auth=none phase=ok`; a failure prints `auth=none phase=<dns|tcp|tls|http>` and exits 1. The probe path calls no `get_github_session`, `github_identity`, `gh` child or environment credential lookup. The existing `tests/support/fakes/dial.py` `ConnectRecorder` gets optional `connect_error` and `tls_error` attributes so a test can fail the TCP dial or the TLS handshake while the real egress, dial and TLS call shapes stay in the code; `RecordingStream.start_tls` records the handshake before it raises. The `web` fake gives the HTTP timeout and records the one request.

### D3: Dry run and documentation follow repository conventions

The command is `@dry_run_class("request-plan")` and declares `--dry-run` with `HELP.options.dry_run`. `diagnose.py` exposes a plan helper: default mode lists `PlannedRequest("GET", "https://api.github.com/rate_limit")`, and `--probe-only` lists `PlannedRequest("GET", "https://github.com/")` with a note for the DNS/TCP/TLS phases. `render_request_plan` prints the plan and returns before any DNS lookup, dial or HTTP request.

The command uses `@app.command("diagnose", help=HELP.gh.diagnose)` and adds its help strings to `src/devops_cli/lang/en/help.py`. The groups that change command help run `uv run devops docs generate`, which updates `docs/commands/gh.md` and `docs/CLI_REFERENCE.md`; `uv run devops docs check` proves the tree is current.

## Rejected alternatives

- **Reuse `devops gh rate-limit` for the budget check.** Its implementation calls `run_gh(["api", "rate_limit"])` (`src/devops_cli/commands/gh.py:1708`) and renders a table; it needs a `gh` child, does not fail on `remaining` 0 and has no `GitHubRateLimitError` path. The new command uses the session directly, as `require_token` does (`src/devops_cli/tf/converge.py:801`), so it works in the Service and reports the error status.
- **Classify phases from one `httpx2` request error.** The HTTP fake sits above the connection pool (`tests/support/fakes/http.py:114`) and can only raise an HTTP transport error, not a TLS handshake error. Message or cause inspection would also be brittle. Separate probes through `vet_addresses`, `VettingBackend` and `start_tls` let the DNS, TCP and TLS fakes fail each phase, and the dial fake already records dial and TLS attempts (`tests/support/fakes/dial.py:104`, `:115`).
- **Add a retry around probes or diagnose calls.** The issue states "Not wanted: A retry loop that hides the failure." The the HTTP fake records each request (`tests/support/fakes/http.py:129`), and `GitHubSession.rest` already retries rate limits and reads that fail with 5xx (`src/devops_cli/github/session.py:114-116`); a second loop would delay the report and hide which attempt failed.
- **Give each Job pod an installation token for the budget read.** Agent containers hold no GitHub credential (`CONTEXT.md:154`, `docs/adr/0061-agent-containers-hold-no-github-credential.md`). The authenticated budget read runs on the host or Service session; the Job pod runs `--probe-only` and prints `auth=none`.
- **Fail below a fixed percentage of the core limit.** The issue gives no threshold, and the endpoint gives the exact exhaustion signal `resources.core.remaining`. The command fails at zero and reports a rate-limit rejection separately.
- **Add a `blackbox_exporter` deployment here.** The alternatives block names `blackbox_exporter` as the open external probe tool, but this repository holds no `blackbox_exporter` manifest (`rg -n "blackbox" k8s src` prints no line) and homelab owns the monitoring deployment. This change adds the in-pod and rate-budget gaps, and the proposal records the tool and cost.

## Risks / Trade-offs

- The HTTP probe uses `http_client` and so performs its own DNS, TCP and TLS connection after the explicit phases. A failure in that internal connect is reported as `http` unless the HTTP phase runs; the earlier phases still separate a DNS, TCP or TLS fault before it. This keeps the one supported HTTP entry point (`src/devops_cli/http/entry.py:75`) and one HTTP attempt.
- The DNS phase uses `DEFAULT_DNS_TIMEOUT_SECONDS` through `avet_addresses`; a resolver thread that does not stop after cancellation can continue in the background, but the command returns at the timeout.
- The default mode uses the existing session retry behavior for a rate-limit or 5xx answer. A rejected call still ends as `github_status=<status>`; the probe path has no retry.
- The live diagnosis after release needs a cluster Job pod and a host run. This plan cannot run it; the tasks carry it as a `Pending an agent:` check.

## Open Questions

None.
