# Tasks

## 1. Diagnose the core rate budget

Kind: behavior. Reads: `src/devops_cli/commands/gh.py`, `src/devops_cli/github/session.py`, `src/devops_cli/exceptions/git.py`, `src/devops_cli/dry_run/requests.py`, `src/devops_cli/lang/en/help.py`, `tests/support/fakes/github.py`. Changes: `src/devops_cli/github/diagnose.py` *(target)*, `src/devops_cli/commands/gh.py`, `src/devops_cli/lang/en/help.py`, `tests/github/test_diagnose.py`, `tests/commands/test_gh_diagnose.py`, `docs/commands/gh.md`, `docs/CLI_REFERENCE.md`.

- [x] 1.1 Write the failing tests first in `tests/commands/test_gh_diagnose.py` and `tests/github/test_diagnose.py`. With the `github_api` fixture, route `GET /rate_limit` and assert that `devops gh diagnose` prints `auth=session core.limit=5000 core.remaining=42` and exits 0 for limit 5000 and remaining 42, prints `auth=session rate_limit_exhausted` and exits 1 for remaining 0, and prints `auth=session github_status=403` and exits 1 for a 403 rate-limit answer. Assert that `devops gh diagnose --dry-run` lists `GET https://api.github.com/rate_limit`, makes no request and exits 0. Add a module test that a missing or non-integer `resources.core.limit` or `resources.core.remaining` raises `GitHubOperationError`. On the base `devops gh diagnose` is an unknown command, so the tests fail.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_gh_diagnose.py tests/github/test_diagnose.py`

- [x] 1.2 Add `src/devops_cli/github/diagnose.py` with the core budget parser and a plan helper that returns `PlannedRequest("GET", "https://api.github.com/rate_limit")`. Add the `diagnose` command to `src/devops_cli/commands/gh.py` after `rate-limit`, with `@dry_run_class("request-plan")`, a `--dry-run` option, and the help string in `src/devops_cli/lang/en/help.py`. In the default path, call `get_github_session().rest("GET", "/rate_limit")` lazily, parse `resources.core.limit` and `resources.core.remaining`, print with `write_stdout`, and exit 1 with `auth=session rate_limit_exhausted` when `remaining <= 0`. Catch `GitHubRateLimitError`, print `auth=session github_status=<status>` where the status comes from `error.details.get("status")` or `none`, and exit 1. Keep `devops gh rate-limit` unchanged and add no retry loop.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_gh_diagnose.py tests/github/test_diagnose.py`
  - Verification: `$ uv run ruff check src/devops_cli/github/diagnose.py src/devops_cli/commands/gh.py src/devops_cli/lang/en/help.py tests/github/test_diagnose.py tests/commands/test_gh_diagnose.py`
  - Verification: `$ uv run mypy src/devops_cli/github/diagnose.py src/devops_cli/commands/gh.py`

- [x] 1.3 Regenerate the command documentation for the new command and help text. Write the new prose in ASD-STE100.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## 2. Add the unauthenticated phase probe

Kind: behavior. Reads: `src/devops_cli/http/egress.py`, `src/devops_cli/http/entry.py`, `src/devops_cli/commands/gh.py`, `tests/support/fakes/dns.py`, `tests/support/fakes/dial.py`, `tests/support/fakes/http.py`. Changes: `src/devops_cli/github/diagnose.py`, `src/devops_cli/commands/gh.py`, `src/devops_cli/lang/en/help.py`, `tests/support/fakes/dial.py`, `tests/commands/test_gh_diagnose.py`, `tests/github/test_diagnose.py`, `docs/commands/gh.md`, `docs/CLI_REFERENCE.md`.

- [x] 2.1 Write the failing tests first in `tests/commands/test_gh_diagnose.py`. Extend `ConnectRecorder` in `tests/support/fakes/dial.py` with optional `connect_error` and `tls_error` attributes, and record each dial and TLS attempt before it raises. With the `dns` and `record_connects` fakes, assert that `devops gh diagnose --probe-only` prints `auth=none phase=dns` and exits 1 when DNS fails, `phase=tcp` when the TCP dial fails, `phase=tls` when the TLS handshake raises `ssl.SSLError`, and `phase=http` with one HTTP request when the `web` fake times out the HTTP probe. Assert that a successful probe with no `GITHUB_TOKEN`, no `GH_TOKEN` and no installation token prints `auth=none phase=ok`, exits 0, makes one request to `https://github.com/`, opens no GitHub session and prints no credential. Assert that `devops gh diagnose --probe-only --dry-run` lists the probe of `https://github.com/`, makes no DNS lookup, connection or request, and exits 0.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_gh_diagnose.py`

- [x] 2.2 Add the `--probe-only` option and help string to the command in `src/devops_cli/commands/gh.py` and `src/devops_cli/lang/en/help.py`. Implement the probe in `src/devops_cli/github/diagnose.py` in order: resolve and vet `CONST_GITHUB_HOST` at `EgressLevel.PUBLIC` with `anyio.run(avet_addresses, ..., DEFAULT_DNS_TIMEOUT_SECONDS)`, dial the first vetted address once with `VettingBackend(EgressLevel.PUBLIC).connect_tcp`, run one `start_tls` with `httpx2.create_ssl_context(verify=True)`, then send one GET to `https://github.com/` through `http_client(EgressLevel.PUBLIC, timeout=..., follow_redirects=False)` with no retry. Print `auth=none phase=ok` and exit 0 on success, or `auth=none phase=<dns|tcp|tls|http>` and exit 1 at the first failed phase. Keep the probe path free of `get_github_session`, `github_identity` and credential variable reads; import and call the session only in the default branch. Update the plan helper for probe-only mode.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_gh_diagnose.py tests/github/test_diagnose.py`
  - Verification: `$ uv run ruff check src/devops_cli/github/diagnose.py src/devops_cli/commands/gh.py src/devops_cli/lang/en/help.py tests/support/fakes/dial.py tests/commands/test_gh_diagnose.py tests/github/test_diagnose.py`
  - Verification: `$ uv run mypy src/devops_cli/github/diagnose.py src/devops_cli/commands/gh.py`

- [x] 2.3 Regenerate the command documentation after adding the option and help text. Write the new prose in ASD-STE100.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## 3. Integration checks

Kind: other. Reads: `openspec/changes/10641-find-why-calls-to-github-com/.openspec.yaml`. Changes: none.

- [x] 3.1 Run the targeted tests, the repository lint target and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_gh_diagnose.py tests/github/test_diagnose.py`
  - Verification: `$ make lint`
  - Verification: `$ uv run devops openspec validate 10641-find-why-calls-to-github-com --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10641-find-why-calls-to-github-com` after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change is deployed, at the earliest 1 hour and at the latest 30 days after the release, run `uv run devops k8s run-job -- gh diagnose --probe-only` for a cluster Job pod and `uv run devops gh diagnose` on the host, and post in one comment on #10641 the `phase`, `core.remaining` and `auth` values that the two commands print.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
