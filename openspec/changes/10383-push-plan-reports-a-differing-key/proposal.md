# Proposal: #10383

## Why

`devops k8s push-secrets --plan` without `--rotate` can print `users.acl (no row) would remove` for a derived key whose planned entry differs from the live value (#10383). A real push removes nothing: it refuses the Secret while a key differs (`src/devops_cli/k8s/secret_push.py:78`). The plan misleads the reader about what the push does.

## What Changes

- `SecretPlan.removed_keys()` in `src/devops_cli/k8s/secret_push.py` excludes each live key whose planned entry is in a blocking state (`differs`, `missing` or `invalid`). Such a key keeps its row state in the plan and is in no removed list.
- A live key with no entry in the table remains in the removed list, so `--plan` still prints `<key> (no row) would remove` and a push still prints `<key> (no row) removed` for it.
- `SecretPlan.data()` keeps omitting blocking entries, because it builds the applied Secret data. No other behavior changes.
- The change alters the plan output of the command `devops k8s push-secrets`, so it has a spec delta for `cluster-secret-keys`.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `cluster-secret-keys`: a live key whose table row is in a blocking state is not listed as removed, while a live key with no table row stays listed as removed.

## Impact

- Source: `src/devops_cli/k8s/secret_push.py` (`SecretPlan.removed_keys`).
- Tests: `tests/k8s/test_cluster_secret_plan.py`.
- No change to `data()`, `changed()`, `secret_line()`, the apply manifest, the command options or any document.
- No new dependency, setting, manifest or network egress.

## Feasibility

**Premise verdict:** holds

- In `src/devops_cli/k8s/secret_push.py:162-168`, `SecretPlan.data()` omits each entry whose state is in `BLOCKING_STATES` (`differs`, `missing`, `invalid`, `:78`). In `:170-174`, `removed_keys()` returns `live.owned_keys - data().keys() - live.foreign_keys`, so it includes each owned live key that has a blocking entry and is absent from `data()`.
- A probe run against this checkout built a `SecretPlan` with a live key `users.acl` and one `DIFFERS` entry, and printed `data: {} removed: ('users.acl',)`. With a second owned live key `legacy` and no entry, it printed `removed2: ('legacy', 'users.acl')`.
- `secret_line` at `src/devops_cli/k8s/secret_push.py:799-811` prints each key of `removed_keys()` as `<key> (no row) would remove` in a preview. `secret_line` is the output of `--plan` (`src/devops_cli/commands/k8s/cluster_secret_push.py:98`).
- The existing test `uv run pytest -q tests/k8s/test_cluster_secret_push.py -k differing_derived` passes and shows the `differs` state of a derived key.

## Existing Tool Considered

The alternatives check in the issue records verdict `none` and names no tool. The web searches in the issue found only external secret-sync operators, which do not change this plan logic. No open, maintained tool or library covers this internal plan-output bug. This change corrects the existing function in place. Cost: about 8,000 tokens to build, 2,000 tokens to keep and fix, and 30 minutes elapsed. Internal code deleted: none.
