## ADDED Requirements

### Requirement: Archived Decisions and Rejected alternatives sections are indexed as doc class decision
The indexer SHALL give the class `decision` to each chunk of `openspec/changes/archive/<change>/design.md` or `proposal.md` whose `section_path` has a level-2 heading `Decisions` or `Rejected alternatives`, in upper or lower case. Subsections SHALL count. Each other chunk SHALL keep the class of its file. Each decision chunk SHALL keep `default_excluded` as `true`.

#### Scenario: An archived design
- **WHEN** a repository holds `openspec/changes/archive/2026-01-01-1-example/design.md` with the headings `## Context`, `## Decisions`, `### 1. One`, `## Rejected Alternatives` and `## Risks`
- **THEN** the chunks of `Decisions`, `1. One` and `Rejected Alternatives` have the class `decision`, the chunks of `Context` and `Risks` have the class `record`, and all of them have `default_excluded` as `true`

#### Scenario: The design of an active change
- **WHEN** the same file is in `openspec/changes/2-example/`
- **THEN** each of its chunks has the class `record`

### Requirement: A pass labels the stored points after a new class rule
When the stored `doc_class_version` is older than the one of the release, the pass SHALL write the class of the release on each point of the repository that holds another class. The write SHALL change the payload only, with no embedding and no new point. The pass SHALL record the version after the last write. A write that fails SHALL fail the pass of that repository.

#### Scenario: The first pass after the release
- **WHEN** the head did not change, and the points of an archived design hold the class `record` of an earlier release
- **THEN** the pass sends one payload write for the points of the decision sections and no embedding request, no other point changes, and the next pass returns `IngestResult.skipped` as `True`

#### Scenario: A write stops midway
- **WHEN** the second of two label writes fails
- **THEN** the pass of the repository fails and records no `doc_class_version`, and the next pass writes the labels that are left

#### Scenario: A dry run
- **WHEN** a person runs `devops ai rag ingest --repo org/repo-a --dry-run`
- **THEN** the plan names the read of the stored classes and the payload write of `org/repo-a`, and no request is sent

## MODIFIED Requirements

### Requirement: Atomic state write
The pass SHALL record `head`, `branch`, `chunker_version` and `doc_class_version` in the metadata of the collection, as one object under the name of the project. It SHALL record them only after `index_workspace` returns. `index_workspace` SHALL remove the recorded state of each project that it scans before it stores a point. The pass SHALL NOT write `head` or `branch` onto a point.

#### Scenario: Failed run records no state
- **WHEN** the indexer raises an error after embedding part of a repository
- **THEN** no metadata write records the new `head` and the next run embeds the files that were not stored

#### Scenario: A pass records the head in the store
- **WHEN** `ingest_repository` indexes `owner/name` at head `abc123` with a new empty data folder
- **THEN** the metadata of the collection holds the key `owner/name` with `head` `abc123` and the version of the chunker, the keys of the other projects stay, and no `repos/owner/name/state.json` exists

#### Scenario: A refill that fails
- **WHEN** the points of a repository are gone, and the pass that indexes them again fails after one file
- **THEN** no `head` is recorded, and the next pass indexes the other files

#### Scenario: A head that comes back after a failed pass
- **WHEN** a pass for a new head stores the new points of a changed file and fails at the delete of the old ones, the remote branch goes back to the head before it, and the next pass runs in a new empty data folder
- **THEN** the next pass indexes the changed file again

### Requirement: Head check with ls-remote
The pass SHALL read the default branch and head with `git ls-remote --symref <remote> HEAD`, and MUST skip cloning and indexing when the stored head equals the remote head, the stored `chunker_version` and `doc_class_version` are not older than the current ones, and `points_intact` is true. A missing version SHALL count as 0. `points_intact` SHALL be false when a `head` is recorded, the data folder holds no count of the project and the store holds no point of it.

#### Scenario: Second run at the same head
- **WHEN** a second pass runs in a new empty data folder at the head recorded in the vector store and `points_intact` returns true
- **THEN** the pass makes no `git clone`, runs no `index_workspace`, and returns `IngestResult.skipped` as `True`

#### Scenario: Re-index when points are not intact
- **WHEN** a pass runs with stored head `abc123` and `points_intact` returns `False`
- **THEN** the pass clones and calls `index_workspace` with `force=True`

#### Scenario: Points that are gone in a new data folder
- **WHEN** a pass runs in a new empty data folder at the recorded head, and the store holds no point of the repository
- **THEN** the pass indexes the repository again

#### Scenario: The same head after a new chunker version
- **WHEN** the version of the chunker goes up, or the stored state holds no version, and two passes run at the recorded head
- **THEN** the first pass embeds each file once, and the second returns `IngestResult.skipped` as `True`

#### Scenario: The same head in an earlier release
- **WHEN** a pass of a release with an earlier chunker version runs at the head that a later version recorded
- **THEN** the pass returns `IngestResult.skipped` as `True`
