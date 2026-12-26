# github-settings-opentofu Specification

## Purpose

The split of the GitHub repository settings between the OpenTofu roots and `devops repos onboard` (ADR 0041, ADR 0063): a root holds each setting that the provider `integrations/github` can hold, and the command writes only the rest. The specs `tf-github-root` and `tf-github-private-root` of dan-petty/homelab hold the rules of the roots, and `github-repository-module` of dan-petty/infra those of the module. `tf-github-agent-guard` holds the apply with `devops tf converge`, and `github-settings-drift` the nightly plan.

## Requirements

### Requirement: An OpenTofu root holds each setting that the provider can hold
The root `tf/github/<owner>` of dan-petty/homelab SHALL declare each public repository of `service.repos`, and `tf/github/<owner>-private` each private one, through the module `tf/modules/github-repository` of dan-petty/infra at a release tag. The module SHALL declare the repository, its vulnerability alerts, its workflow permissions, its ruleset `main` and its environment `release` with the variable `RELEASE_APP_CLIENT_ID`.

#### Scenario: Each repository of the Service has an entry
- **WHEN** an operator compares `service.repos` with the keys of `repositories.yaml` of the two roots
- **THEN** each repository of `service.repos` is a key of one root

#### Scenario: The live settings match the roots
- **WHEN** a run of CronWorkflow `github-settings-drift` ends after `devops tf converge` applied each merged change of the roots
- **THEN** the log of each `plan-stack` container of the two roots shows a plan with no change

### Requirement: The main ruleset holds only rules of the provider
The ruleset `main` of each repository SHALL hold no rule that `integrations/terraform-provider-github` cannot hold, because an update of the provider drops it. The rules `code_quality` and `code_coverage` SHALL live in the ruleset `quality` of the repository until the provider holds them (`integrations/terraform-provider-github#3664`). `devops tf converge` SHALL make the move of a rule that `main` still holds.

#### Scenario: The rules of the two rulesets
- **WHEN** an operator runs `devops gh api repos/<owner>/<repo>/rulesets/<id> --jq '[.rules[].type]'` for the rulesets `main` and `quality` of a public repository of a root
- **THEN** the types of `main` hold neither `code_quality` nor `code_coverage`, and the types of `quality` hold `code_quality`

### Requirement: The state of a root holds no secret value
No root and no module SHALL declare a resource that keeps a secret value in the state: an Actions, Dependabot or Codespaces secret, or a webhook. Row 6 of `devops repos onboard` SHALL seal the release key.

#### Scenario: No secret resource
- **WHEN** an operator runs `git grep -nE 'resource "github_(actions_(environment_)?secret|actions_organization_secret|dependabot_secret|codespaces_secret|repository_webhook)"' -- 'tf/*.tf'` in dan-petty/infra and in dan-petty/homelab
- **THEN** each command finds no line
