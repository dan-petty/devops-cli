# Proposal: #10384

## Why

Row 6 of `devops repos onboard` can seal the release App private key into an environment `release` that each branch can deploy to (#10384). This occurs when the template ref of the repository renders `environments`: the row then reads no protection. It occurs with `--only 6`, after a write of row 5 that fails, and when the environment holds a branch policy that row 5 keeps.

## What Changes

- Row 6 reads the branch policy of each environment that gets the release key, at each template ref, before it seals or rotates the key.
- With a branch policy other than `main` only, row 6 is `person` and writes nothing.
- A plan that also runs row 5 keeps row 6 `pending` for an environment of the baseline that GitHub does not have, because row 5 creates it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `repos-onboard/cli`: the check of the branch policy applies at each template ref.

## Impact

`src/devops_cli/github/onboard/settings_rows.py`, `docs/repos/onboard.md` and the specification `repos-onboard/cli`. The change fits one pull request.

## Feasibility

The source confirms the premise: `release_secret_row` in `settings_rows.py` calls `_release_environment_fault` only when `_environments(baseline)` is empty. The new tests of the rendered `environments` path failed before the fix.

## Existing Tool Considered

The alternatives check of #10384 found no tool that checks the branch policy of an environment before a secret write. The fix reuses the check that the other path has, and it adds no library. The change deletes no internal code.
