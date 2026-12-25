## REMOVED Requirements

### Requirement: review-data scans the sweep clone path
**Reason**: The daily Workflow wrote scanner data that nothing read, and ADR 0081 removes it (#11298).
**Migration**: None. A person runs `devops review fetch-databases` and `devops review rules fetch` on a workstation.
