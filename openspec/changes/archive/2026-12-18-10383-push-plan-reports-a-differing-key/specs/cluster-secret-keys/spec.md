# Spec Delta

## ADDED Requirements

### Requirement: A key in a blocking state is not listed as removed
A live key that the table has an entry for in a blocking state (`differs`, `missing` or `invalid`) SHALL NOT appear in the removed-key list of its Secret's plan. `devops k8s push-secrets --plan` SHALL show only the row state of such a key and MUST NOT print `<key> (no row) would remove` for it. A push SHALL NOT list such a key as removed.

#### Scenario: Differing key is excluded from removed keys
- **WHEN** a live Secret owns key `users.acl` and the plan holds an entry for `users.acl` in state `differs`, `missing` or `invalid`
- **THEN** the removed-key list of the Secret's plan does not contain `users.acl`, and `--plan` output does not contain `users.acl (no row) would remove`

### Requirement: A key with no row stays in the removed keys
A live key with no entry in the table SHALL remain in the removed-key list of its Secret's plan when `devops-cli` owns it alone. `devops k8s push-secrets --plan` SHALL print `<key> (no row) would remove` for it, and a push SHALL print `<key> (no row) removed` for it.

#### Scenario: No-row key is still listed as removed
- **WHEN** a live Secret owns key `legacy` alone and the table has no entry for `legacy`
- **THEN** the removed-key list of the Secret's plan contains `legacy`, and `--plan` output contains `legacy (no row) would remove`
