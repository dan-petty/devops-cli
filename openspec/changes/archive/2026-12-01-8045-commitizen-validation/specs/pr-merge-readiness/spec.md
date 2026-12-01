## REMOVED Requirements

### Requirement: A pull request body must keep the form
**Reason**: No rule judges the text of a delivery body.
**Migration**: "Readiness judges no form of a delivery body".

### Requirement: Every problem of the body is one blocker
**Reason**: The blocker kind of the body form is gone.
**Migration**: "Readiness judges no form of a delivery body".

## ADDED Requirements

### Requirement: Readiness judges no form of a delivery body
`devops pr check-readiness` SHALL add no blocker for the form of the title or of the body of a delivery. The item rules SHALL still hold the one closing issue of the pull request and its archived change.

#### Scenario: A short body
- **WHEN** the body of a delivery is `x` and nothing else blocks the pull request
- **THEN** the verdict holds no blocker

## MODIFIED Requirements

### Requirement: A compare answer at the file limit is reported
The command `devops pr check-readiness` SHALL report a compare answer that holds GitHub's limit of 300 files as a possibly truncated file list, and SHALL name that limit.

#### Scenario: The compare answer holds 300 files
- **WHEN** The compare endpoint returns exactly 300 files.
- **THEN** The readiness output names GitHub's limit of 300 files and holds no grounding blocker that names a change folder missing from the list.

#### Scenario: The rules that read no file still apply
- **WHEN** The compare endpoint returns exactly 300 files, and the pull request closes two issues.
- **THEN** The verdict holds the blockers of the closing issues beside the one blocker that names the limit.

#### Scenario: No suppression is named for a partial list
- **WHEN** The compare endpoint returns exactly 300 files, one of them is a path that a review.toml suppression covers, and the base keeps no change folders.
- **THEN** The verdict names no suppression and holds one warning that names the limit.

#### Scenario: An implement draft at the limit
- **WHEN** The compare answer of an implement pull request holds exactly 300 files.
- **THEN** The draft readiness refuses the pull request with a reason that names GitHub's limit of 300 files.
