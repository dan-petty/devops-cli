## Why

`devops repos onboard` reports each row that reads the baseline as `not readable` for a template ref with no `templates/github-repository.schema.json`. dan-petty/github-workflows#229 (2026-12-13) deleted that file, because the OpenTofu module of dan-petty/infra validates its input. The roadmap Service then filed #10257 with six false missing dependencies.

## What Changes

- The baseline validates the settings file only when the template holds the schema at the ref of the baseline.
- A settings file with no schema must still be a mapping.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `repos-onboard/cli`: the schema check applies only to a template ref that holds the schema.

## Impact

`src/devops_cli/github/onboard/baseline.py`, `docs/repos/onboard.md` and the specification `repos-onboard/cli`. #7497 replaces the settings rows with OpenTofu and removes this check with them.
