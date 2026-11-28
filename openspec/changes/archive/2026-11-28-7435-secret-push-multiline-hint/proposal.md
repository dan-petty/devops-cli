# Proposal: #7435

## Why
Multi-line keyring credentials (`service.github_app.private_key`, `renovate.github_app_private_key`, `argocd.github_app_private_key`, and `infra.ssh_private_key`) cannot be pasted reliably into `devops config set <option>` on a single line. When `devops k8s push-secrets` finds one missing, `_store_hint` still tells the operator to run `devops config set <option>` without `--from-file <key-file>`.

## What Changes
- Add a `multi_line: bool = False` field to `KeyringSource` and `KeyringSourceModel`, and a `multi_line: bool = False` keyword-only argument on `KeyringSource.for_credential`.
- Forward `multi_line` in `_build_plain_source` and `_build_secret_entry`.
- Set `multi_line=True` on the private-key `KeyringSource` entries for `infra.ssh_private_key`, `renovate.github_app_private_key`, and `service.github_app.private_key` in `CLUSTER_SECRETS`, and set `multi_line = true` on `argocd.github_app_private_key` in `tests/fixtures/cluster-secrets.toml`.
- Update `_store_hint` in `secret_push.py` to append ` --from-file <key-file>` when a `KeyringSource` has `multi_line=True`.

## Capabilities

### Modified Capabilities
- `cluster-secrets-loader`: Mark multi-line private-key `KeyringSource` entries in the cluster Secret table and forward `multi_line` from `cluster-secrets.toml`.

## Impact
- `src/devops_cli/k8s/cluster_secrets.py`
- `src/devops_cli/k8s/secret_push.py`
- `tests/fixtures/cluster-secrets.toml`
- `tests/k8s/test_cluster_secret_push.py`, `tests/k8s/test_cluster_secret_plan.py`, `tests/k8s/test_cluster_secrets.py`

## Feasibility
Verified against `src/devops_cli/k8s/cluster_secrets.py` (`KeyringSource`, `KeyringSourceModel`, `CLUSTER_SECRETS`), `src/devops_cli/k8s/secret_push.py` (`_store_hint`, `_missing_hint`), and `tests/fixtures/cluster-secrets.toml` (`argocd/devops-notifier`). `devops config set` already supports `--from-file` for multi-line values.

## Existing Tool Considered
Reuses the existing `KeyringSource` and Pydantic `KeyringSourceModel` definitions and the `_store_hint` helper in `secret_push.py`; no new dependency or external tool applies (~10 lines of change vs introducing a separate schema generator).
