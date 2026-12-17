# Proposal: #10423

## Why
The baseline ruleset of the template holds a `code_quality` rule. Row 4 of `devops repos onboard`
reports that the plan of the account has no Code Quality, but row 10 still wants to add the rule.
The nightly drift check then reports each repository without the rule, and `RepositorySettingsDrift`
fires.

## What Changes
Row 10 leaves out the `code_quality` rule of the baseline when
`GET /repos/<repo>/code-quality/setup` answers 404.

## Capabilities
- `repos-onboard/cli`: one added requirement.

## Impact
A repository on a plan with Code Quality keeps the current behavior. A live `code_quality` rule
stays.

## Feasibility
The log of the drift Job of 2026-12-17 showed `rules.code_quality.parameters.severity: errors` as
the pending line of the drifting repositories, next to `4. Code Quality: not available`. With this
change, `devops repos onboard dan-petty/dotfiles --plan --only 4,10` shows row 10 as present.

## Existing Tool Considered
The change uses the answer of GitHub that row 4 reads. It builds no new client.
