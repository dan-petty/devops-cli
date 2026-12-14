## REMOVED Requirements

### Requirement: The step admits only bot pull requests and enforces bounds
**Reason**: The step now settles conflicts on all open same-repo pull requests from trusted authors and bots regardless of `owner/*` labels or person commits (#9927).
**Migration**: Replaced by `The step admits trusted same-repo pull requests and enforces bounds`.

## ADDED Requirements

### Requirement: The step admits trusted same-repo pull requests and enforces bounds
The step `fix-conflict` SHALL admit open same-repo PRs targeting the default branch from trusted authors (`OWNER`, `MEMBER`, `COLLABORATOR`) and bots, regardless of `owner/*` labels or person commits. It SHALL refuse forks, untrusted authors, non-default base branches, stopped items (`implement.stopped`), and head mismatches. It SHALL enforce a soft cap of 2 rounds, a hard cap of 4 rounds, and at most one model round per `<base>:<head>`.

#### Scenario: A trusted person pull request with person commits is resolved
- **WHEN** `fix-conflict --confirm` runs on a same-repo pull request authored by a trusted person with person-authored commits and an `owner/human` label
- **THEN** the step rebases the branch onto the default branch and pushes the resolved single commit with `--force-with-lease`

#### Scenario: A fork or untrusted author pull request is refused
- **WHEN** `fix-conflict` runs on a fork pull request or a pull request authored by an untrusted external account
- **THEN** the step refuses the pull request and makes no changes

#### Scenario: A stopped item is refused
- **WHEN** the item holds `implement.stopped`
- **THEN** the step refuses the pull request and does not modify the branch

#### Scenario: Caps enforce round limits
- **WHEN** a pull request reaches 4 rounds or exceeds the soft cap without reducing conflicted files
- **THEN** the step halts further attempts
