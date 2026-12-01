# release-urgent-merge Specification

## Purpose
When the release pull request of release-please merges without a person: each release pull request gets GitHub auto-merge with the release App token, so an urgent fix needs no person.

## Requirements

### Requirement: The release App token turns on the auto-merge, and only for an update
The step `Enable auto-merge on the release pull request` SHALL use the release App token, so the merge starts the `Release` run that creates the release. It SHALL not run in the run of a release merge or when release-please returned no release pull request.

#### Scenario: The token and the condition
- **WHEN** a push to `main` updates the release pull request
- **THEN** the live check `devops gh api repos/:owner/:repo/pulls/<number> --jq .auto_merge.enabled_by.login` gives the login of the release App

### Requirement: The urgent-fix rule is declared and documented
`.github/labels.yml` SHALL declare the labels `release-now` and `scope/security`, and `RELEASE_CYCLE.md` SHALL name `release-now`, `priority/p0-critical`, `scope/security` and `priority/p1-high` in its rule.

#### Scenario: The label and the procedure
- **WHEN** `.github/labels.yml` and `RELEASE_CYCLE.md` are read
- **THEN** the labels `release-now` and `scope/security` are declared, and the procedure names each of the four labels

### Requirement: Each release pull request gets auto-merge
In each `Release` run that opens or updates a release pull request, the job `Release / Release Please`, which `.github/workflows/release.yml` calls from the library `github-workflows`, SHALL turn on GitHub auto-merge with the squash method for that pull request, so an urgent fix needs no person.

#### Scenario: The release pull request of a push
- **WHEN** a push to `main` opens or updates the release pull request
- **THEN** the live check `devops gh api repos/:owner/:repo/pulls/<number> --jq .auto_merge.merge_method` gives `squash`
