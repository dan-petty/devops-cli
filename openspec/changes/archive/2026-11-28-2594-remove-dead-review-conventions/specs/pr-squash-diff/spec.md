## MODIFIED Requirements

### Requirement: A PR review reads the diff that the squash merge applies
The command `devops review pr` SHALL read the files and the diff of a pull request from the compare of the tip of its base branch and its head commit, and SHALL read the base text at the merge base of that compare. It MUST NOT read the pulls files endpoint or the diff of the pulls endpoint, and MUST NOT read a file at the `base.sha` of the pull request payload.

#### Scenario: A moved merge base
- **WHEN** a merge of the base branch into the pull request moved its merge base, the payload's `base.sha` and the pulls files and diff endpoints still name the old base, and the compare of the base branch and the head commit names another merge base
- **THEN** the review pages hold only the files of the compare, the base text is read at the merge base of the compare, and no request names `base.sha` or the pulls files path

#### Scenario: The base worktree
- **WHEN** the fetch of the pull request head into the local checkout succeeds
- **THEN** the base worktree of the review is at the merge base of the compare

#### Scenario: A diff that names no reviewable file
- **WHEN** the diff names no reviewable file and the review posts its comment
- **THEN** the comment lists the files of the compare that the review read, less the deleted files, and the command reads the file list only one time
