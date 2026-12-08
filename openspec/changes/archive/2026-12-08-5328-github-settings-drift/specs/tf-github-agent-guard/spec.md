## ADDED Requirements

### Requirement: Optional repository field on tf.stacks entries
`TFStackConfig` in `tf.stacks` SHALL accept an optional `repo` (`owner/name`) field defaulting to `None`, while existing entries without `repo` continue to load unchanged, and `devops config get <key> --json` SHALL emit JSON objects for model list items.

#### Scenario: TFStackConfig loads with and without repo and serializes cleanly
- **WHEN** `tf.stacks` contains one entry with `repo` and another without `repo`
- **THEN** both entries load cleanly and `devops config get tf.stacks --json` returns valid JSON objects

### Requirement: Drift-check token propagation for tf/github plans
When `service.github_app.drift_check` is `true`, non-dry-run `tf/github` drift and plan runs SHALL mint an installation token from `service_github_app` scoped exclusively to `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` and pass it to `tofu` as `GITHUB_TOKEN`.

#### Scenario: Tofu receives Service App drift token instead of reader token
- **WHEN** `service.github_app.drift_check` is `true` during `devops tf drift` or `devops tf plan` on a `tf/github` stack
- **THEN** the minted installation token requests `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` only, without touching `devops-settings-reader`, and `tofu` receives it in `GITHUB_TOKEN`
