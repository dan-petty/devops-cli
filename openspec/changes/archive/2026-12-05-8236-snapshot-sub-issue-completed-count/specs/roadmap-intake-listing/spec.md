## MODIFIED Requirements

### Requirement: Sub-issue count
When a changed issue joined or left a parent that the read did not return, intake SHALL move the sub-issue count of that parent by one. When a sub-issue of a parent that the read did not return closes or reopens, or when a closed sub-issue joins or leaves such a parent, `merged()` SHALL move the parent's `sub_issues_completed` count by one using the sub-issue's held and changed records with zero extra GitHub requests.

#### Scenario: A sub-issue joins one parent and leaves another
- **WHEN** Issue 11 joins parent 10, which has 2 sub-issues, and issue 13 leaves parent 12, which has 1
- **THEN** Parent 10 has 3 sub-issues and parent 12 has 0

#### Scenario: A sub-issue closes between two reads
- **WHEN** The held listing holds parent #10 with `sub_issues=2` and `sub_issues_completed=0`, and its sub-issue #11 as open. The changed listing holds #11 as closed, with parent #10, and holds no record of #10.
- **THEN** `merged()` returns #10 with `sub_issues=2` and `sub_issues_completed=1`.

#### Scenario: A sub-issue reopens between two reads
- **WHEN** The held listing holds parent #10 with `sub_issues=2` and `sub_issues_completed=2`, and its sub-issue #11 as closed. The changed listing holds #11 as open, with parent #10, and holds no record of #10.
- **THEN** `merged()` returns #10 with `sub_issues=2` and `sub_issues_completed=1`.

#### Scenario: A closed sub-issue joins a parent
- **WHEN** The held listing holds parent #10 with `sub_issues=2` and `sub_issues_completed=1`, and holds #12 with no parent. The changed listing holds #12 as closed, with parent #10, and holds no record of #10.
- **THEN** `merged()` returns #10 with `sub_issues=3` and `sub_issues_completed=2`.

#### Scenario: A closed sub-issue leaves a parent
- **WHEN** The held listing holds parent #10 with `sub_issues=2` and `sub_issues_completed=1`, and its sub-issue #12 as closed. The changed listing holds #12 with no parent, and holds no record of #10.
- **THEN** `merged()` returns #10 with `sub_issues=1` and `sub_issues_completed=0`.

## ADDED Requirements

### Requirement: The incremental read sends one listing request
The incremental read of the changed issues MUST send one listing read and no request for each issue.

#### Scenario: An incremental read of three changed issues
- **WHEN** `IncrementalListing.read` runs on a held snapshot with a watermark, and its `read_issues` callable counts its calls and returns 3 changed issues.
- **THEN** The callable counts 1 call, and the result holds the 3 changed issues with their new records.
