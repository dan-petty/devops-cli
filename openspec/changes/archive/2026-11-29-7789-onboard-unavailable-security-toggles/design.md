# Design

## Decisions
- Have `_enabled(session, path, *, empty_answer)` return `bool | None`: `None` when `empty_answer` is `False` and GitHub answers `403` (`HTTPStatus.FORBIDDEN`) or `404` (`GitHubNotFoundError`), and `False` when `empty_answer` is `True` and GitHub answers `404`.
- In `security_row()`, record `key` in `unavailable` when `_enabled()` returns `None`, so row 3 reports `not available on this plan: <keys>` without scheduling a write or failing the drift check.

## Rejected alternatives
- **Check `ctx.private` before calling the endpoint**: rejected because GitHub's feature availability can depend on plan as well as visibility (e.g., `immutable_releases` is available on `dan-petty/homelab` despite `private: true`, whereas `private_vulnerability_reporting` returns `404`). Reading the HTTP `403`/`404` response directly matches `_settings_endpoint()` (`src/devops_cli/github/onboard/settings_rows.py:359-361`) and avoids duplicating GitHub plan rules.
- **Ignore `404` on `vulnerability_alerts` too**: rejected because GitHub's `GET /repos/{owner}/{repo}/vulnerability-alerts` endpoint returns `204` when enabled and `404` when disabled (`empty_answer=True` in `src/devops_cli/github/onboard/settings_rows.py:324-329`).
