## Why

`devops repos onboard` reports each row that reads the baseline as `not readable` for a template ref with no `templates/github-repository.schema.json`. dan-petty/github-workflows#229 (2026-12-13) deleted that file, because the OpenTofu module of dan-petty/infra validates its input. The roadmap Service then filed #10257 with six false missing dependencies.

The same change removed the keys `repository`, `vulnerability_alerts`, `actions_workflow_permissions` and `environments` from the rendered file. Rows 5 and 6 then read `skipped` for a repository with a release flow, so no path set the release key.

## What Changes

- The baseline validates the settings file only when the template holds the schema at the ref of the baseline.
- A settings file with no schema must still be a mapping, with the shape that row 10 reads.
- Row 6 follows the answer `release_flow` when the rendered file holds no `environments`. It seals the key only when only the branch `main` deploys to `release`. Else it gives the agent step that applies the OpenTofu root.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `repos-onboard/cli`: the schema check applies only to a template ref that holds the schema. Rows 5 and 6 work with a rendered file that holds no `environments`.

## Impact

`src/devops_cli/github/onboard/`, `docs/repos/onboard.md` and the specification `repos-onboard/cli`. #7497 replaces the settings rows with OpenTofu and removes these checks with them.
