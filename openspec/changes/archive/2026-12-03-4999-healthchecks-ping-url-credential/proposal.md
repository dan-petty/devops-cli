# Proposal

## Why

All alerts go to Mattermost in the same cluster. When the cluster, Prometheus, Alertmanager or Mattermost stops, no alert reaches a person. An outside Healthchecks check reports a stopped alert path, and it needs a ping URL that stays out of git. Item #4999 was re-scoped on 2026-11-26: the Watchdog rule, the Alertmanager route and the Secret mount are in `dan-petty/homelab` (#378). This repository keeps the credential and its test.

## What Changes

- Add the optional managed credential `healthchecks.ping_url` (keyring entry `healthchecks_ping_url`) to `CREDENTIALS` in `src/devops_cli/config/env.py`, next to `mattermost.alerts_hook`.
- Add `tests/k8s/test_cluster_secret_healthchecks.py`: the credential declaration.
- Declare the keyring entry in `tests/security/test_config_declarations.py`, and regenerate `docs/ENV_VARS.md`.
- Put no `stack="infra"` row in `src/` or in the fixture. The row of the cluster is data of the environment tree and belongs to #378.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `stack-credential-sync`: the managed credential `healthchecks.ping_url`.

## Impact

- Source: `src/devops_cli/config/env.py`
- Tests: `tests/k8s/test_cluster_secret_healthchecks.py`, `tests/security/test_config_declarations.py`
- Documents: `docs/ENV_VARS.md` (generated)
- A person sets the value with `devops config set healthchecks.ping_url` after the Healthchecks account and check exist.

## Feasibility

- `src/devops_cli/config/env.py` holds `mattermost.alerts_hook` as one `Credential` entry, and `KeyringSource.for_credential` in `src/devops_cli/k8s/cluster_secrets.py` reads the keyring name from it. A new entry needs no loader change.
- `tests/k8s/test_cluster_secret_source.py::test_no_moved_stack_rows_remain` forbids a `stack="infra"` row in `src/`, so the row belongs to the environment tree (#378).

## Existing Tool Considered

Healthchecks (BSD-3-Clause, hosted Healthchecks.io free tier) is the receiver, as the alternatives check of #4999 records. This change builds no monitor and no ping service. It declares only the keyring credential.
