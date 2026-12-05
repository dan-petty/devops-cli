# Design

## Decisions
- Store `service.github_app.installation_ids` as a casefolded `dict[str, int]` validated on load (`is_name_segment`, no `.` or duplicate casefolded owner keys, integer ID `> 0`, rejecting `bool`) with `installation_id_for(owner)`.
- Resolve installation IDs deterministically from explicit `owner`/`repository`, `token_repository`, active `repo_scope` (`current_repo()`), or `request_scope` (`request_labels()["repo"]`); fail closed via `ConfigurationError` without HTTP requests when an owner is absent or ambiguous.
- Key App installation tokens in `process._github_tokens` by `(app.ledger_key, permissions_key)` while keeping `None` for non-App `gh` tokens, and retain per-installation `GitHubSession` entries in `_SESSIONS` when `identity.renews` is True.
- Verify every owner installation in `check_installation_grant()` at Service start, check all `service.repos` owners in `validate_service_mode()` and ConfigMap rendering, and reject App webhooks whose `installation.id` is unknown or does not match the payload repository owner.

## Rejected alternatives
- Keeping `installation_id` alongside `installation_ids`: rejected under AGENTS Rule 8 ("Write as merged") to keep one canonical configuration surface without fallback ambiguity.
- Falling back to the first entry in `installation_ids` when an explicit/scoped owner is absent: rejected as unsafe cross-tenant fallback.
