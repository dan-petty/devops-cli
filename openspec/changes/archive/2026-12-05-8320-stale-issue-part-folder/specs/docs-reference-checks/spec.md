## MODIFIED Requirements

### Requirement: Delivered issue named as open
The docs check SHALL report `<path>:<line>: #<issue> with "<cue>"` for each sentence of a hand-written or generated document, or of an ADR in force, that names the number of an issue whose archived change folder the branch adds, when that sentence also holds a pending cue. An added active change folder under `openspec/changes/` MUST NOT count as delivery of its issue.

#### Scenario: Change folder and pending cue
- **WHEN** the branch adds the archived change folder of issue 4563 (`openspec/changes/archive/2026-12-03-4563-shared-github-budget/proposal.md`) and `docs/CLUSTER.md` holds the line `until #4563 lands`
- **THEN** `check_stale_issue_cues` returns the finding `docs/CLUSTER.md:1: #4563 with "until"`

#### Scenario: Part folder keeps a correct line
- **WHEN** the branch adds the active change folder `openspec/changes/4563-shared-github-budget/proposal.md` and `docs/CLUSTER.md` holds the line `once #4563 lands`
- **THEN** `check_stale_issue_cues` returns no finding

#### Scenario: Cue in another sentence
- **WHEN** the branch adds the archived change folder of issue 2162 and `docs/TESTING.md` holds the line `The plan landed (#2162). The row waits until a person stops it.`
- **THEN** `check_stale_issue_cues` returns no finding

#### Scenario: Cue in the issue sentence
- **WHEN** the branch adds the archived change folder of issue 2162 and `docs/TESTING.md` holds the line `The row waits until a person stops it (#2162).`
- **THEN** `check_stale_issue_cues` returns one finding for line 1

#### Scenario: The finding names the issue and the cue
- **WHEN** the branch adds the archived change folder of issue 8177 and `docs/TESTING.md` holds the line `The row waits until a person stops it (#8177).`
- **THEN** the finding is `docs/TESTING.md:1: #8177 with "until"`

#### Scenario: Another number on the same line
- **WHEN** the branch adds the archived change folder of issue 2162 and `docs/TESTING.md` holds the line `Not yet (#9999)`
- **THEN** `check_stale_issue_cues` returns no finding

#### Scenario: No pending cue
- **WHEN** the branch adds the archived change folder of issue 2162 and `docs/TESTING.md` holds the line `Delivered in #2162`
- **THEN** `check_stale_issue_cues` returns no finding
