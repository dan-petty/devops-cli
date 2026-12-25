# Proposal: #11579

## Why

`devops devcontainer export-state` leaves out each file in which `find_secret` finds a secret. `find_secret` also reports the path of a file after the word `token`, so the archive loses an ordinary note (#11579). A person must then move the note by hand.

## What Changes

- The path of a file that is made of words stays as written after the word `token`, in output and in the check of `export-state`.
- The help of `export-state` says that no option includes a file that the command left out, and why.

## Capabilities

- Modified: `secret-masking` (one new requirement).
- Modified: `devcontainer-agent-state` (two new requirements).

## Impact

- Code: `src/devops_cli/security/sanitizer.py`, `src/devops_cli/lang/en/help.py`
- Tests: `tests/security/test_secret_redaction.py`, `tests/commands/test_devcontainer_export_state.py`
- Documents: `docs/DEVCONTAINER_USAGE.md` and the generated command pages
- No option, setting, label or dependency changes. The change is in one pull request with #11540 and #11642, because it edits the same file.

## Feasibility

**Premise verdict:** holds

| Text | Result of `main` |
| --- | --- |
| ``The token: `docs/TESTING.md` tells how.`` | `The token=<masked-token> tells how.` |
| `x-token=/var/run/secrets/app/token` | `x-token=<masked-token>` |

- With each of the two lines in a memory note, `export-state` of `main` leaves out the note with the reason `masked-token`.

## Existing Tool Considered

`gitleaks` 8.30.1 is in the devcontainer. `gitleaks dir` finds no secret in the two lines above. But it also finds none in `db_password: correct-horse-battery`, which `find_secret` reports. As the check of the export, it would let the password of a person into the archive. `find_secret` stays the check.
