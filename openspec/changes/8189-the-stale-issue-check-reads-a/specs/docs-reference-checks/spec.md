## MODIFIED Requirements

### Requirement: Delivered issue named as open
The docs check SHALL report `<path>:<line>: #<issue> with "<cue>"` for each sentence of a hand-written or generated document, or of an ADR in force, that names the number of an issue whose change folder the branch adds, when that sentence also holds a pending cue.

#### Scenario: Change folder and pending cue
- **WHEN** the branch adds the change folder of issue 2162 and `docs/TESTING.md` holds the line `Not yet (#2162)`
- **THEN** `check_stale_issue_cues` returns the finding `docs/TESTING.md:1: #2162 with "not yet"`

#### Scenario: Cue in another sentence
- **WHEN** the branch adds the change folder of issue 2162 and `docs/TESTING.md` holds the line `The plan landed (#2162). The row waits until a person stops it.`
- **THEN** `check_stale_issue_cues` returns no finding

#### Scenario: Cue in the issue sentence
- **WHEN** the branch adds the change folder of issue 2162 and `docs/TESTING.md` holds the line `The row waits until a person stops it (#2162).`
- **THEN** `check_stale_issue_cues` returns one finding for line 1

#### Scenario: The finding names the issue and the cue
- **WHEN** the branch adds the change folder of issue 8177 and `docs/TESTING.md` holds the line `The row waits until a person stops it (#8177).`
- **THEN** the finding is `docs/TESTING.md:1: #8177 with "until"`

#### Scenario: Another number on the same line
- **WHEN** the branch adds the change folder of issue 2162 and `docs/TESTING.md` holds the line `Not yet (#9999)`
- **THEN** `check_stale_issue_cues` returns no finding

#### Scenario: No pending cue
- **WHEN** the branch adds the change folder of issue 2162 and `docs/TESTING.md` holds the line `Delivered in #2162`
- **THEN** `check_stale_issue_cues` returns no finding

### Requirement: An archived change folder counts
The docs check SHALL take the issue number from a change folder that the branch adds under the OpenSpec archive directory.

#### Scenario: Archived change folder
- **WHEN** the branch adds the archived change folder of issue 1847 and `docs/TESTING.md` holds the line `tracked in #1847`
- **THEN** `check_stale_issue_cues` returns the finding `docs/TESTING.md:1: #1847 with "tracked in #1847"`
