# Tasks

## 1. The help of `explain` names only options that exist

Kind: docs. Changes: `src/devops_cli/lang/en/help.py`, `docs/CLI_REFERENCE.md`, `docs/commands/roadmap.md`.

- [x] 1.1 Name `implement --plan` and the report of a stage Job in the help text, and make the documents again.
  - Verification: `$ ! git grep -n "stage --plan" -- src/devops_cli/lang docs openspec/specs`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
