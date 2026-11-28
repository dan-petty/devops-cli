# cluster-secrets-loader Spec Delta

## ADDED Requirements

### Requirement: Multi-line flag on private-key keyring sources
The loader SHALL accept an optional `multi_line` boolean on `KeyringSourceModel` (default `false`) and forward it to `KeyringSource.multi_line`, and the cluster Secret table SHALL mark the private-key `KeyringSource` entries (`service.github_app.private_key`, `renovate.github_app_private_key`, `argocd.github_app_private_key`, and `infra.ssh_private_key`) with `multi_line=True` so missing-key push hints include `--from-file <key-file>`.

#### Scenario: Missing multi-line private key names `--from-file <key-file>` in push hints
- **WHEN** `push-secrets` reports a missing `KeyringSource` whose `multi_line` flag is `true`
- **THEN** `_store_hint` appends ` --from-file <key-file>` to `; store it with \`devops config set <option>\``

#### Scenario: Missing single-line keyring entry omits `--from-file <key-file>`
- **WHEN** `push-secrets` reports a missing `KeyringSource` whose `multi_line` flag is `false`
- **THEN** `_store_hint` formats the command as `; store it with \`devops config set <option>\`` without `--from-file <key-file>`
