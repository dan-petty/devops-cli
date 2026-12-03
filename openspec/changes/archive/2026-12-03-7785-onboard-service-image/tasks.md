# Tasks

## 1. The token of the onboard round (behavior)

- [x] 1.1 Write the failing tests: each permission set keeps its own token, and the round asks for the onboard set and gives the set of the Service back after it.
  - Verification: `$ uv run devops ci test tests/github/test_github_app_identity.py tests/github/onboard/test_service_onboard.py`
- [x] 1.2 Add `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS`, run `run_onboard_for_repo` in its phase scope, and keep one token for each permission set in `core/process.py`. Move the tests that pinned the one kept token to the map.
  - Verification: `$ uv run devops ci test tests/github/test_github_app_identity.py tests/github/onboard/test_service_onboard.py tests/github/test_github_session.py tests/github/test_github_rate_limiter.py tests/config/test_isolation_tripwire.py tests/core/test_process.py`

## 2. The webhook URL step (behavior)

- [x] 2.1 Write the failing test: the step of row 12 names the variable of `service.webhook_url` and no `devops config set`.
  - Verification: `$ uv run devops ci test tests/commands/test_repos_onboard.py`
- [x] 2.2 Change `webhook_url_step` to name the Service overrides and the variable of the setting.
  - Verification: `$ uv run devops ci test tests/commands/test_repos_onboard.py`

## 3. Copier in the Service image (image)

- [x] 3.1 Add `python/copier.in` and `python/copier.txt` (`uv pip compile --universal --generate-hashes --python-version=3.14 copier.in --output-file=copier.txt`), the stage `copier`, its link in `service-deps`, `copier --version` in `service-smoke`, the file in `.dockerignore`, and the `pip-compile` manager in `.github/renovate.json`.
  - Verification: `$ uv run devops ci --check --only hadolint`

## 4. Documents

- [x] 4.1 Change steps 2, 4, 6 and 10 of `docs/repos/onboard.md` to agent steps with a limit and a review. Add the section on the round of the Service. Name the onboard set in `docs/CLUSTER.md` and in the Status History of ADR 0015.
  - Verification: `$ uv run devops ci docs`

## Workflow follow-up

- The value of `service.webhook_url` in the Service overrides is a change of dan-petty/homelab (dan-petty/homelab#674).
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
