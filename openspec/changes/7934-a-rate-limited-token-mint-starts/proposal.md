# Proposal: #7934

## Why

A rate-limited exchange of the App JWT for an installation token starts no wait (#7934). `mint_installation_token` sends the exchange over `session_client()`, a plain client, so no rule of the session paces it and no code records the wait that GitHub asks for. The next request of the identity sends the exchange again at once, and GitHub can ban a client that keeps sending while it is rate limited. A ban halts every operation of the Service.

## What Changes

- `hold_for_rate_limit` records the hold of a rate limit that no request of the session retries: the `retry-after` that GitHub named, else the `secondary_rate_wait` floor of 60 s, and one throttle on the ledger.
- `hold_requests` writes the hold into the identity's quota ledger, `wait_hold` reads it back for another thread or process and sleeps it outside the limiter's lock. The two other callers of `hold_requests`, the session retry and `run_gh`, then hold across processes too.
- `_rate_limit_error` of `src/devops_cli/github/error_classifier.py` gives `retry_after` to the details of `GitHubRateLimitError` when GitHub named the wait.
- `_session_github_token` of `src/devops_cli/core/process.py` waits the hold of the installation before it takes `_GITHUB_TOKEN_LOCK`, and records the hold of a rate-limited mint after the lock is free.
- The docstring of `mint_installation_token` says that the error carries the wait and that the installation's ledger holds it.
- The change fits one pull request.

## Capabilities

### New Capabilities

This change adds no capability.

### Modified Capabilities

- `github-app-identity`: A rate-limited exchange holds the installation's requests, An exchange that names no wait holds them for sixty seconds, A 403 that names a rate limit holds them too, The hold is recorded after the token lock and waited before it

## Impact

- Code: `src/devops_cli/github/rate_limiter.py`, `src/devops_cli/github/error_classifier.py`, `src/devops_cli/github/app_installation.py`, `src/devops_cli/core/process.py`
- Tests: `tests/github/test_github_rate_limiter.py`, `tests/github/test_github_app_identity.py`, `tests/core/test_process.py`
- The quota ledger file of each identity gains a `held_until` value under `_global`.
- A rate-limited mint waits the hold before it sends the exchange again.

## Feasibility

- The run confirms these probe lines word for word: "The path `src/devops_cli/github/app_installation.py` is a file of the staging commit." and "The path `src/devops_cli/github/rate_limiter.py` is a file of the staging commit." and "The path `src/devops_cli/core/process.py` is a file of the staging commit."
- `git grep -n "def hold_requests" -- src/devops_cli/github/rate_limiter.py` gives `src/devops_cli/github/rate_limiter.py:930`, and `git grep -n "hold_requests" -- src/devops_cli/github/app_installation.py` finds no caller: the mint records no hold.
- `_exchange` of `src/devops_cli/github/app_installation.py:429` builds a `GitHubAPI` over `session_client()` of `src/devops_cli/github/session_transport.py:195`, which gives a plain client, and not the paced client of the session: the exchange waits no ledger.
- `_rate_limit_error` of `src/devops_cli/github/error_classifier.py:178` gives the path, the page and the HTTP status to the details of the error, and no wait, so the caller of a rate-limited mint reads no `retry-after`.
- `_GITHUB_TOKEN_LOCK` is a `threading.Lock` at `src/devops_cli/core/process.py:300`, `_session_github_token` mints under it at `src/devops_cli/core/process.py:448`, and `_github_pin` reads the token for a `gh` child at `src/devops_cli/core/process.py:560`: a `gh api rate_limit` child of a limiter refresh reads the token of the process that mints it.
- `DEFAULT_GH_SECONDARY_RATE_WAIT` is `60.0` at `src/devops_cli/config/defaults.py:1304`, the floor of a rate limit that names no wait.
- The answer of GitHub to a rate-limited exchange: not checked, because this run makes no live mint. The first checks of the implementation run against the fakes of `tests/support/fakes/`: `uv run devops ci test tests/github/test_github_rate_limiter.py`, then `uv run devops ci test tests/github/test_github_app_identity.py tests/core/test_process.py`.
- The live check that a person runs against GitHub is `uv run devops gh api rate_limit`, which reads the quota and the reset of the identity.

## Existing Tool Considered

The alternatives check of the issue body records the verdict none: no open, maintained tool or library covers the need, and its searches found only generic HTTP guidance for 429 and `retry-after`. The check lists the lacks: no per-installation wait shared across requests, no record of the reset after the token lock frees, and no lock order that avoids the token-lock deadlock. The change therefore extends the limiter that the repository already has, `src/devops_cli/github/rate_limiter.py`, and builds no new limiter. The change deletes no internal code.
