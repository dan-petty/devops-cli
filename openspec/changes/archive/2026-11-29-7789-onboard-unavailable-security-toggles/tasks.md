# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/github/onboard/test_onboard_rows.py` for unavailable `private_vulnerability_reporting` / `immutable_releases` (404/403) and disabled `vulnerability_alerts` (404)
  - Verification: `$ uv run devops ci fail-to-pass --base origin/main`
- [x] 1.2 Update `_enabled()` and `security_row()` in `src/devops_cli/github/onboard/settings_rows.py` to treat `403`/`404` on `empty_answer=False` toggles as `not available on this plan`
  - Verification: `$ uv run devops ci test tests/github/onboard/test_onboard_rows.py`

## 2. Documents

- [x] 2.1 Update row 3 description in `docs/repos/onboard.md`
  - Verification: `$ uv run devops ci docs`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
