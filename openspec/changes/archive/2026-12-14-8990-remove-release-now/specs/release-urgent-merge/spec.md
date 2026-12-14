# release-urgent-merge Specification Delta

## REMOVED Requirements

### Requirement: The urgent-fix rule is declared and documented
**Reason**: The shared release workflow turns on GitHub auto-merge for every release pull request, so no workflow reads the `release-now` label or the old urgent-fix label rule (#8990).
**Migration**: Remove `release-now` from `.copier-answers.yml`, `.github/labels.yml`, and the owner-only release pattern, and delete the live label after merge.
