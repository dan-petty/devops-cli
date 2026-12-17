# Proposal: #10416

## Why
`devops repos onboard dan-petty/devops-cli --confirm` would add the required check `PR title / Semantic PR title` to the ruleset of `main` (#10416). No workflow of the repository reports it since commit 2156609 removed `.github/workflows/pr-title.yml`, so each pull request would stay blocked. Two sources require it: the render of the template at the ref of `.copier-answers.yml`, and `github/repository.yaml` of this repository.

## What Changes
- Row 10 does not add a check of the baseline ruleset when a commit removed each rendered workflow that reports it. A warning line names the check, also when another source still requires it.
- The `--dry-run` read list names the two new reads of row 10.
- `github/repository.yaml` requires `Semantic PR title`, the check of `.github/workflows/pr-checks.yml`.

## Capabilities

### Modified Capabilities
- `repos-onboard/cli`: the baseline no longer adds every check. It adds no check of a removed workflow.

## Impact
A repository that removed a rendered workflow gets no required check of it from the baseline. The live ruleset, the repository file and the check runs still require their checks.

## Feasibility
On 2026-12-17, `--plan` listed the check among the required checks of row 10 and listed `.github/workflows/pr-title.yml (removed by commit 2156609)` under the kept files. The live ruleset `main` requires `OpenSpec`, `Semantic PR title`, `Static Analysis` and `Tests & Coverage`. A render of the template at v0.19.1 holds the check in `github/repository.yaml` and the workflow that reports it.

## Existing Tool Considered
The row reuses the removal read of row 9 (#9161) and PyYAML, which the command already uses to read the render. No tool gives the check names of a workflow before a run of it.
