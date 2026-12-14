# Proposal: Adopt the Labels workflow of the repository template (#8871)

## Why

`.copier-answers.yml` already pins `v0.19.0` of `dan-petty/github-workflows`, and `.github/workflows/labels.yml` is already in the tree. Three repository documents (`CONTRIBUTING.md`, `docs/repos/onboard.md`, and ADR 0041 section 4) still name `devops gh label sync` or `devops repos onboard` row 8 as the writer of `scope/*` labels.

## What Changes

- Update `CONTRIBUTING.md` to name the workflow Labels (`.github/workflows/labels.yml`) as the creator and updater of `scope/*` labels from `.github/labels.yml`, keeping `devops gh label sync` for workflow labels.
- Update row 8 in `docs/repos/onboard.md` to state that a differing file label gets its values from the workflow Labels of the template while row 8 keeps creating missing labels.
- Update ADR 0041 section 4 in place (status is `proposed`) to record that the workflow Labels manages `scope/*` labels from `.github/labels.yml` while `devops repos onboard` keeps creating missing labels.

## Impact

- Affected files: `CONTRIBUTING.md`, `docs/repos/onboard.md`, `docs/adr/0041-opentofu-holds-the-repository-settings.md`.
- Post-merge verification: dispatch `.github/workflows/labels.yml` on `main` and confirm `scope/spec` has color `DCDCD6` and its declared description.
