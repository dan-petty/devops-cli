## ADDED Requirements

### Requirement: Generate and rotate keyring-only Secret table keys
`devops config set <key> --generate` and `devops config set <key> --generate --rotate` SHALL accept any keyring key (`source.option is None`) of a cluster Secret table row declaring a `generator`, store the generated value in that keyring entry with `--dry-run` making zero writes, print zero characters of any generated or stored value, and keep raising `Unknown config key: '<key>'` for keys matching neither a config setting nor a generated keyring-only row.

#### Scenario: Generate, rotate, suppress output, dry-run, and reject unknown key
- **WHEN** `devops config set searxng_secret_key --generate`, `devops config set grafana_renderer_token --generate --rotate`, `devops config set searxng_secret_key --generate --rotate --dry-run`, and `devops config set no_such_key --generate --rotate` run against the Secret table and a fake keyring
- **THEN** generated keys are written on apply without leaking any 8-character substring of the value, dry-run preserves the existing keyring value without writes, and `no_such_key` exits non-zero reporting `Unknown config key: 'no_such_key'`
