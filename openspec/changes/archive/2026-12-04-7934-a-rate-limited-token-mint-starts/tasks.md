# Tasks

## 1. Keep the installation's hold in its ledger

Kind: behavior. Reads: `src/devops_cli/github/rate_limiter.py`, `tests/github/test_github_rate_limiter.py`. Changes: `src/devops_cli/github/rate_limiter.py`, `tests/github/test_github_rate_limiter.py`.
Adds: `hold_for_rate_limit`, `wait_hold`

- [x] 1.1 Write first in `tests/github/test_github_rate_limiter.py` the tests `test_a_hold_of_one_limiter_waits_a_second_limiter_of_the_same_ledger` and `test_a_rate_limit_with_no_retry_after_holds_the_secondary_wait`: a limiter of a persisted ledger records a hold of 30 s, a second limiter over the same file waits 30 s on the fake clock, and a hold that names no wait waits the 60 s floor and counts one throttle.
  - Verification: `$ uv run devops ci test tests/github/test_github_rate_limiter.py` fails on the base
- [x] 1.2 In `src/devops_cli/github/rate_limiter.py`, write `held_until` into the `_global` object of `save_disk_quota`, read it back in `_load_disk_global_meta`, take the larger value in `_sync_from_disk_locked`, and persist the hold in `hold_requests`. Add `hold_for_rate_limit` for the wait of `retry_after` else `secondary_rate_wait` with one throttle, and `wait_hold` for that sleep through `clock.sleep` outside `_lock`. The value of `held_until` is wall time from `time.time()`, as `_held_until` is, so the `clock` fixture moves it when it advances a wait.
  - Verification: `$ uv run devops ci test tests/github/test_github_rate_limiter.py` passes
- [x] 1.3 Check the two other callers of `hold_requests`, in `src/devops_cli/github/session_transport.py` and in `run_gh` of `src/devops_cli/github/rate_limiter.py`. Their holds now reach the second limiter of the same ledger, and no test of them changes.
  - Verification: `$ uv run devops ci test tests/github/test_github_session.py tests/github/test_github_rate_limiter.py` passes

## 2. Carry the wait of a rate-limited exchange

Kind: behavior. Reads: `src/devops_cli/github/error_classifier.py`, `src/devops_cli/github/app_installation.py`, `tests/github/test_github_app_identity.py`. Changes: `src/devops_cli/github/error_classifier.py`, `src/devops_cli/github/app_installation.py`, `tests/github/test_github_app_identity.py`.
Adds: `retry_after`

- [x] 2.1 Write first in `tests/github/test_github_app_identity.py` the test `test_a_rate_limited_exchange_carries_the_wait_github_asked_for`: the fake API answers the exchange with 429 and `retry-after: 30`, and the test asserts that the raised `GitHubRateLimitError` gives 30.0 in its `retry_after` detail.
  - Verification: `$ uv run devops ci test tests/github/test_github_app_identity.py` fails on the base
- [x] 2.2 In `src/devops_cli/github/error_classifier.py`, give `retry_after` to the details that `_rate_limit_error` builds when GitHub names the header. In `src/devops_cli/github/app_installation.py`, say in the docstring of `mint_installation_token` that the rate-limit error carries the wait and that the installation's ledger holds the next exchange.
  - Verification: `$ uv run devops ci test tests/github/test_github_app_identity.py` passes

## 3. Wait the hold before the token lock

Kind: behavior. Reads: `src/devops_cli/core/process.py`, `tests/core/test_process.py`, `tests/github/test_github_app_identity.py`, `src/devops_cli/github/rate_limiter.py`. Changes: `src/devops_cli/core/process.py`, `tests/core/test_process.py`, `tests/github/test_github_app_identity.py`.
Adds: `_wait_github_hold`, `_hold_after_rate_limited_mint`

- [x] 3.1 Write first in `tests/core/test_process.py` the test `test_a_refresh_that_reads_the_token_finishes_while_the_hold_is_waited` (it asserts that the refresh ends and that the wait of the refresh is at most the hold), `test_a_renewal_that_is_rate_limited_holds_the_next_mint_while_the_kept_token_serves` and `test_a_valid_kept_token_waits_no_hold`, and in `tests/github/test_github_app_identity.py` the tests `test_a_429_holds_the_next_exchange_for_the_retry_after`, `test_a_429_with_no_retry_after_holds_sixty_seconds` and `test_a_403_with_retry_after_holds_the_header`: a recorded hold, a fake `gh` child that reads the token, and five requests on a fake clock.
  - Verification: `$ uv run devops ci test tests/core/test_process.py tests/github/test_github_app_identity.py` fails on the base
- [x] 3.2 In `src/devops_cli/core/process.py`, wait the installation's hold in `_wait_github_hold` through the limiter of `github_identity().key`, and only when a mint is due: the process is the App and the kept token of the scope is missing or its renewal is due. `_wait_github_hold` returns at once for a process that is not the App, so `github_identity` does not call `github_token` again. A caller with a valid kept token waits no hold. Take the wait before `_GITHUB_TOKEN_LOCK`, not under it. Record the hold in `_hold_after_rate_limited_mint` with the `retry_after` detail of the error, for the App only, after the lock is free. Keep the error in a local variable in two places: the `except GitHubRateLimitError` around the lock, and the inner `except GitHubUnreadError, GitHubRateLimitError` that lets a kept token serve. The record then runs when a renewal is rate limited and the kept token serves.
  - Verification: `$ uv run devops ci test tests/core/test_process.py tests/github/test_github_app_identity.py` passes
