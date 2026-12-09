# Proposal: #9161

## Why
Row 9 of `devops repos onboard` adds each template file that the default branch lacks. It does not ask if the repository removed the file on purpose. The Service opened "ci: add the files of the repository template" again after each owner decision: `.github/workflows/pr-title.yml` (removed in #9137) in devops-cli#9145 and #9159, and `.copier-answers.yml` (removed in #273 and #274) in devtools#282 and #286.

## What Changes
Row 9 reads the history of the default head for each missing file. It skips a file that a commit in that history removed, lists it as kept with the commit, and logs the skip. A file that no commit ever held is still added. An open template pull request that holds a removed file loses it with the next commit.

## Capabilities
Adds the requirement "Row 9 does not add a file that a merged commit removed" to `repos-onboard/service`.

## Impact
A repository cannot get a removed template file back through the template pull request. To get it back, the repository adds it in its own pull request.

## Feasibility
Fake GitHub tests with a merged commit that removes `.copier-answers.yml` and `.github/labels.yml` show the old code writing both and the new code writing neither. The commits API with a `path` filter lists only the commits that change the path.

## Existing Tool Considered
Git history through the GitHub commits API. Copier has `_exclude`, but that is a setting of the template, not of one repository.
