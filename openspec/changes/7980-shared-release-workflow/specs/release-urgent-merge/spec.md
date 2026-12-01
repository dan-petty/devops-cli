## ADDED Requirements

### Requirement: Each release pull request gets auto-merge
In each `Release` run that opens or updates a release pull request, the job `Release / Release Please`, which `.github/workflows/release.yml` calls from `dan-petty/github-workflows`, SHALL turn on GitHub auto-merge with the squash method for that pull request, so an urgent fix needs no person.

#### Scenario: The release pull request of a push
- **WHEN** a push to `main` opens or updates the release pull request
- **THEN** the live check `devops gh api repos/dan-petty/devops-cli/pulls/<number> --jq .auto_merge.merge_method` gives `squash`

## MODIFIED Requirements

### Requirement: The release App token turns on the auto-merge, and only for an update
The step `Enable auto-merge on the release pull request` SHALL use the release App token, so the merge starts the `Release` run that creates the release. It SHALL not run in the run of a release merge or when release-please returned no release pull request.

#### Scenario: The token and the condition
- **WHEN** a push to `main` updates the release pull request
- **THEN** the live check `devops gh api repos/dan-petty/devops-cli/pulls/<number> --jq .auto_merge.enabled_by.login` gives the login of the release App

## REMOVED Requirements

### Requirement: An urgent fix turns on auto-merge of the release pull request
**Reason**: The step that this requirement names does not exist. Each release pull request gets auto-merge (#6851).
**Migration**: The requirement "Each release pull request gets auto-merge" holds the behavior.
