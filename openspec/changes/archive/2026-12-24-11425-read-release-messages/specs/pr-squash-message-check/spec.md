# pr-squash-message-check delta

## REMOVED Requirements

### Requirement: Parse the pull request squash message
**Reason**: release-please 17.13.1 reads the messages that its old parser refused (#11425).
**Migration**: None. The Release run of dan-petty/github-workflows v0.22.8 or later uses that version.

### Requirement: Run the squash check in PR Checks
**Reason**: The script and its test are gone (#11425).
**Migration**: The job `Semantic PR title` keeps the check of the title and of the UI bundle.

### Requirement: Release title CLI runs with Python stdlib only
**Reason**: The requirement is not about the squash message.
**Migration**: The capability `pr-title-labels` holds it with the same text.
