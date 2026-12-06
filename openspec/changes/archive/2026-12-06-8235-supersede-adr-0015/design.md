# Design

## Decisions

1. **Create ADR 0058 (`0058-github-app-token-sets-and-write-guards.md`) superseding ADR 0015**: Captures all six active permission sets (`CONST_GITHUB_APP_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_PUBLISH_TOKEN_PERMISSIONS`), explains Administration write requirements on drift and onboard tokens, documents `RouteWriter`/`--confirm`/`--plan` write guards, webhook verification and sender refusal, Kubernetes Secret / workstation keyring storage, and restates all active rules and rejected options from ADR 0015 (dropping the obsolete no-webhook sentences).
2. **Move every active citation in `src/` and `tests/` to ADR 0058**: Keeps `tests/invariants/test_adr_superseded_citations.py` passing (`0` stale citations).
3. **Add ADR 0058 content checks in `tests/invariants/test_adr_records.py`**: Guards against accidental removal of token sets, write guards, webhook/private-key rules, or restated rejected options.

## Rejected alternatives

- **Amend ADR 0015 a seventh time**: Rejected because `docs/adr/README.md` forbids further amendments after the third amendment and when the body contradicts code.
- **Refer to ADR 0015 without restating active rules**: Rejected because alternatives checks and tooling read only ADRs in force, ignoring superseded records.
