# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests: a 403 with a rate-limit message and no rate-limit header waits, raises the rate limit and halts nothing, for a session write, a token mint and the `redeliver` row, and a suspension message stays a refused identity
  - Verification: `$ uv run devops ci test tests/github/test_github_errors.py tests/github/test_service_limits.py tests/github/test_github_app_identity.py tests/github/test_hook_redelivery.py`
- [x] 1.2 Read the rate-limit phrases from the message of a 403 in `is_rate_limited`
  - Verification: `$ uv run devops ci test tests/github/test_github_errors.py tests/github/test_service_limits.py tests/github/test_github_app_identity.py tests/github/test_hook_redelivery.py`

## 2. Documents

- [x] 2.1 Add the Status History line to ADR 0006
  - Verification: `$ uv run devops ci test tests/invariants/test_adr_records.py`

## Workflow follow-up

- The `redeliver` row has no limit on the requests of a round and does not read each page back to its cursor: #7920.
- Pending a person: after the release, remove the halt record and restart the Service (`docs/CLUSTER.md`).
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
