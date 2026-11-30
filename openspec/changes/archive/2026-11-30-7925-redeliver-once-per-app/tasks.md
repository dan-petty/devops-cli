# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for one round for each App, a valid JWT on each attempt and resend, a refused attempt, and the end of a round
  - Verification: `$ uv run devops ci test tests/github/test_hook_redelivery.py`
- [x] 1.2 Give the round to the first repository of `service.repos`, sign the bearer after the wait of each attempt, and go on after one refused attempt
  - Verification: `$ uv run devops ci test tests/github/test_hook_redelivery.py tests/roadmap/test_roadmap_status_rows.py`

## 2. Documents

- [x] 2.1 Update rule IN6 of `docs/SERVICE_PATTERNS.md`
  - Verification: `$ uv run devops ci docs`

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
