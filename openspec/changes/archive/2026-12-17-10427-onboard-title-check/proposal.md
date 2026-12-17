# Proposal: #10427

## Why
Row 9 of `devops repos onboard` adds `github/repository.yaml` from the render. The render requires
the check of each template workflow, also of one that the repository removed, such as
`PR title / Semantic PR title`. After the merge, `--confirm` requires the check, and each pull
request into the default branch stays blocked.

## What Changes
The settings file that row 9 adds holds no required check of a removed workflow.

## Capabilities
- `repos-onboard/cli`: one added requirement.

## Impact
Only a repository that removed a template workflow and holds no `github/repository.yaml`.

## Feasibility
A test with the fakes of GitHub gave a repository without `pr-title.yml` and without the settings
file: the file on the template branch required `PR title / Semantic PR title`.

## Existing Tool Considered
ruamel.yaml, a dependency already, edits the file and keeps its comments.
