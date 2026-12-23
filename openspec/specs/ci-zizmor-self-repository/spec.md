# ci-zizmor-self-repository Specification

## Purpose

Ensure GitHub Actions workflows resolve same-repository actions and reusable workflows from the running workflow commit using `$/`.

## Requirements

### Requirement: Workflows use self-repository syntax
`.github/zizmor.yml` SHALL keep `self-repository` enabled with no ignore, and workflows under `.github/workflows/` SHALL reference local actions and reusable workflows with `$/` instead of `./`.

#### Scenario: zizmor and actionlint pass with self-repository enabled
- **WHEN** `zizmor` and `actionlint` run on `.github/workflows/`
- **THEN** both hooks exit 0 with no `self-repository` finding
