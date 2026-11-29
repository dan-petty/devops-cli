# Proposal: #7789

## Why
In `devops repos onboard` row 3 (`security_row`, #7789), `_enabled()` treats any `404` (`GitHubNotFoundError`) as disabled (`False`) for every toggle in `_TOGGLES`. For `private_vulnerability_reporting` and `immutable_releases` (`empty_answer=False`), GitHub returns `200 {"enabled": false}` when disabled and HTTP `404` when the repository or plan does not support the feature (such as private vulnerability reporting on a private repository). As a result, the nightly `repos-drift` check reports `private_vulnerability_reporting: true` as `pending` drift on private repositories instead of `not available on this plan`.

## What Changes
- Update `_enabled()` and `security_row()` in `src/devops_cli/github/onboard/settings_rows.py` so `empty_answer=False` toggles (`private_vulnerability_reporting`, `immutable_releases`) treat HTTP `403` and `404` as unavailable (`not available on this plan` in row 3's reason) rather than `pending` drift, matching `_settings_endpoint()`.
- Keep `vulnerability_alerts` (`empty_answer=True`) treating `404` as disabled (`False`).
- Update `docs/repos/onboard.md` row 3 description.
- Add an `ADDED` requirement in `repos-onboard` because `devops repos onboard` row 3 output and exit status on unavailable security toggles are observable behavior.

This change fits in one pull request.

## Capabilities

### Modified Capabilities
- `repos-onboard`: row 3 treats `403` and `404` responses on `empty_answer=False` security toggles (`private_vulnerability_reporting`, `immutable_releases`) as `not available on this plan` instead of `pending` drift.

## Impact
- `src/devops_cli/github/onboard/settings_rows.py`
- `tests/github/onboard/test_onboard_rows.py`
- `tests/support/github_repository.py`
- `docs/repos/onboard.md`

## Feasibility
Confirmed against live GitHub REST API responses on 2026-11-29:
- `GET /repos/dan-petty/homelab/private-vulnerability-reporting` and `GET /repos/dan-petty/danielpetty.com/private-vulnerability-reporting` (both `private: true`) return HTTP `404 Not Found`.
- `GET /repos/dan-petty/homelab/immutable-releases` and `GET /repos/dan-petty/danielpetty.com/immutable-releases` return `200 {"enabled":false,"enforced_by_owner":false}`.
- In `src/devops_cli/github/onboard/settings_rows.py:309-401`, `_settings_endpoint()` already marks `403`/`404` as unavailable, while `_enabled()` returns `False` on `404`.

## Existing Tool Considered
No external tool replaces the GitHub REST API check inside `devops repos onboard` row 3; this is a 10-line fix in existing `devops-cli` code (`settings_rows.py:309-401`). No internal code is deleted.
