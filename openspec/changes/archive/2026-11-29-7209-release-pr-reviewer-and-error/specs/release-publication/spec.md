## ADDED Requirements

### Requirement: Release pull request review guard reads GitHub REST pull request fields
The `Request review on the release pull request` step of `.github/workflows/release.yml` SHALL read `.user.login` and `.requested_reviewers` from `gh api "repos/$REPOSITORY/pulls/$number"` rather than from the release-please `pr` output.

#### Scenario: Release pull request already has reviewer or owner author
- **WHEN** `Request review on the release pull request` runs for an open release pull request
- **THEN** the workflow fetches `repos/$REPOSITORY/pulls/$number` and skips requesting `dan-petty` if the author or any requested reviewer matches `dan-petty`
