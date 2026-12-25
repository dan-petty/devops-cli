# roadmap-intake-listing Specification

## Purpose
The snapshot of the issue listing that intake keeps between runs, in `devops roadmap intake`, `devops roadmap sweep` and `devops roadmap metrics`, so that a run reads and parses only the open issues and the issues that changed since the last run, and GitHub stays the source of truth.

## Requirements

### Requirement: Incremental listing read
With a snapshot that it can read from, a run SHALL read the open issues with `state=open`. It SHALL then read the changed issues with `state=all`, `sort=updated`, `direction=desc` and the watermark of the snapshot in `since`. Each issue of the two reads SHALL replace its record, and the record of the later read SHALL win. Every other record SHALL come from the snapshot.

#### Scenario: A later run reads only the changed issues
- **WHEN** The snapshot holds 120 issues, 20 of them open, and GitHub lists the 20 open issues as changed since the watermark
- **THEN** The run sends one listing request with `state=open` and one with `since=<watermark>`, and it returns 120 issues, with the new title of each changed issue

#### Scenario: An unchanged issue is not read again
- **WHEN** GitHub lists issue 2 as changed and does not list the closed issue 1
- **THEN** The record of issue 1 is the record that the snapshot holds

#### Scenario: An issue closes between the two reads
- **WHEN** The read of the open issues gives issue 2 as open, and the read of the changes gives it as closed
- **THEN** The listing and the snapshot hold issue 2 as closed

### Requirement: Watermark
Intake MUST store as the next watermark the earlier of the start of the read and the newest `updated_at` of the listing, less 60 seconds.

#### Scenario: An issue changed during the read
- **WHEN** The read starts at 10:00:00 and the newest `updated_at` is 10:00:30
- **THEN** The snapshot stores 09:59:00 as its watermark

#### Scenario: The local clock is ahead of GitHub
- **WHEN** The read starts at 10:10:00 and the newest `updated_at` is 10:00:00
- **THEN** The snapshot stores 09:59:00 as its watermark

### Requirement: Full read
Intake SHALL read the whole listing and replace the snapshot when neither the local file nor the shared tier of `valkey-devops` keeps a fit snapshot of the repository, and on `--full`. A snapshot is fit when it can be read, its schema key is the key of the current `IssueRecord` schema, and its last full read is younger than 24 hours. The shared tier keeps no snapshot of a private repository. A local snapshot file that cannot be read SHALL give a warning that names its file.

#### Scenario: First run
- **WHEN** No snapshot is kept for the repository in the local file or in the shared tier
- **THEN** The request holds no `since` parameter, and the run keeps a snapshot with every issue of the listing

#### Scenario: The flag, another version or an old full read
- **WHEN** A snapshot is kept and the run has `--full`, or each kept snapshot holds the schema key of another version of `IssueRecord`, or the last full read of each kept snapshot is 25 hours old
- **THEN** The request holds no `since` parameter, and the new snapshot replaces the old one

#### Scenario: A snapshot that cannot be read
- **WHEN** The snapshot file holds no valid JSON, and the shared tier keeps no fit snapshot of the repository
- **THEN** The run logs a warning that names the file, reads the whole listing and keeps a new snapshot

#### Scenario: A fit shared snapshot and no local file
- **WHEN** No local snapshot is kept, and the shared tier keeps a fit snapshot of the public repository
- **THEN** The run reads the open issues and the changes since the watermark of the shared snapshot, and keeps a local snapshot with every issue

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

### Requirement: The count of an open parent follows the read of the open issues
The read of the open issues SHALL give the sub-issue count of each open parent at that time. A change of a sub-issue that this read shows SHALL NOT move that count again. When an open sub-issue changes after this read, or a sub-issue that the snapshot holds as closed reopens, the listing SHALL move the count. A sub-issue that the snapshot holds as open can close before this read and reopen after it. The completed count MAY then be one too high for one run.

#### Scenario: A sub-issue closed before the read of the open issues
- **WHEN** The read of the open issues gives the open parent #10 with `sub_issues=2` and `sub_issues_completed=1` and does not give its sub-issue #11. The read of the changes gives #11 as closed.
- **THEN** The listing holds #10 with `sub_issues=2` and `sub_issues_completed=1`.

#### Scenario: A sub-issue closes after the read of the open issues
- **WHEN** The read of the open issues gives the open parent #10 with `sub_issues=2` and `sub_issues_completed=0`, and its sub-issue #11 as open. The read of the changes gives #11 as closed.
- **THEN** The listing holds #10 with `sub_issues=2` and `sub_issues_completed=1`.

#### Scenario: A sub-issue joins an open parent after the read of the open issues
- **WHEN** The read of the open issues gives the open parent #10 with `sub_issues=0`, and the open issue #11 with no parent. The read of the changes gives #11 with parent #10.
- **THEN** The listing holds #10 with `sub_issues=1`, so #10 is a tracker.

### Requirement: Atomic snapshot write
Intake SHALL write the snapshot through a temporary file and a rename in its directory. A failed write SHALL keep the earlier snapshot and log a warning that names the file.

#### Scenario: A failed write keeps the old snapshot
- **WHEN** The directory of the snapshot refuses the write
- **THEN** The old snapshot file is unchanged, the run logs a warning that names it, and the run returns the issues it read

### Requirement: Dry run names both reads
`devops roadmap intake --dry-run` SHALL list the read of the open issues, the read of the changed issues and the full read, each with the condition that selects it. With `--full`, it SHALL list only the full read.

#### Scenario: The dry run without and with --full
- **WHEN** A dry run is planned without `--full`, and again with it
- **THEN** The first plan lists the open read, the changed read and then the full read, and the second lists only the full read

### Requirement: Repository name stays in the snapshot directory
The file store SHALL refuse a repository name that holds a `..` segment.

#### Scenario: A name that climbs out
- **WHEN** The file of the repository `../outside` is asked for
- **THEN** The store raises `SecurityError`

### Requirement: Schema key of the snapshot
The snapshot SHALL hold as its schema key the first 16 hex characters of the sha256 of the JSON schema of `IssueRecord`, and not the version of devops-cli.

#### Scenario: A release that keeps the record schema
- **WHEN** devops-cli 1.0.0 kept the snapshot, and devops-cli 2.0.0 with the same `IssueRecord` reads it
- **THEN** The run sends one listing request with `state=open` and one with `since=<watermark>`

### Requirement: A number that is no issue of the repository leaves the listing
When GitHub answers a read of a number with status 404 or with an answer that names another issue, the store SHALL take the record of that number out of its listing. When the listing of the store held the record, `IncrementalListing` SHALL leave the record out of each later read of the repository and out of the snapshot that the read keeps.

#### Scenario: A round drops the record of a redirected read
- **WHEN** the snapshot of a lane holds the open items 7 and 8, GitHub does not list issue 7 as changed and answers the read of issue 7 with issue 12 of another repository, and a round of the lane reads item 7 by its number
- **THEN** the read returns None, the store of that round lists item 8 only, the store of the next round lists item 8 only, and the snapshot that the next round keeps holds issue 8 only

#### Scenario: A read with status 404
- **WHEN** the snapshot of a lane holds the open items 7 and 8, and GitHub answers the read of issue 7 with status 404
- **THEN** the read returns None, and the store of that round and of the next round lists item 8 only

### Requirement: A dropped number stays out until GitHub lists it
`IncrementalListing` SHALL leave out the record of a dropped number whichever copy of the snapshot a read starts from. The number SHALL stay out until GitHub lists it as open or changed, or until the next full read.

#### Scenario: Another copy of the snapshot holds the record
- **WHEN** a round of a lane dropped the record of issue 7, and the snapshot store then gives a copy that holds issue 7 again
- **THEN** the store of the next round of that lane lists item 8 only

#### Scenario: GitHub lists the number again
- **WHEN** a round of a lane dropped the record of issue 7, and GitHub then lists issue 7 as changed since the watermark
- **THEN** the store of the next round lists the items 7 and 8

### Requirement: A delivery that says that an issue left drops its record in each lane
A trigger of a delivery `issues` with the action `transferred` or `deleted` SHALL put the number of its issue in `TriggerBatch.left` of each lane that it wakes. A trigger of another event or action SHALL NOT. The round of a lane SHALL drop the record of each number of `TriggerBatch.left` from the listing of the lane before any row runs, with no GitHub read of that number, and SHALL log one warning for it.

#### Scenario: A batch names the numbers that left
- **WHEN** a lane worker gets the triggers `issues` `transferred` for 12, `issues` `labeled` for 14, `issues` `deleted` for 15 and `pull_request` `deleted` for 16 before a round
- **THEN** the batch of the round holds the subjects 12, 14, 15 and 16 and the left numbers 12 and 15, and the batch of a later trigger `issues` `edited` for 12 holds no left number

#### Scenario: The round of a lane drops the record
- **WHEN** the snapshot of a lane holds the open item 7, GitHub lists issue 7 no more, and `service_job` runs with a batch whose `left` holds 7
- **THEN** the store of the next round does not list item 7, the fake GitHub holds no request of `repos/acme/widgets/issues/7`, and the log holds the one line `#7 is no issue of acme/widgets now: a delivery says that it left. The lane status leaves it out.`

#### Scenario: A batch of another delivery drops nothing
- **WHEN** `service_job` runs with a batch of a delivery `issues` `labeled` for the subject 7
- **THEN** the store of the next round lists item 7

### Requirement: The lanes of a process share one parsed snapshot
The lanes of one process SHALL share one parsed snapshot of each repository. A read SHALL start from the snapshot that a listing of the process loaded or kept, and SHALL load from its store only when the process holds none. A read that changes no record and no watermark SHALL write no snapshot file. The reads of one repository SHALL run one after the other, and the reads of two repositories SHALL NOT wait for each other.

#### Scenario: A second lane reads the same repository
- **WHEN** one lane read the repository, and another lane with its own store reads it again with no change
- **THEN** the store of the second lane gets no `load` call and no `save` call, and the record of each closed issue is the same object as in the first read

#### Scenario: A quiet repository keeps its shared tier
- **WHEN** a read changes nothing, and the store of its lane has a shared tier
- **THEN** the store gets one `refresh` call and no `save` call, so the shared tier checks the visibility of the repository and renews its copy

#### Scenario: A changed record is saved once
- **WHEN** a read returns one changed record, and a second lane then reads the same change
- **THEN** the store of the first lane gets one `save` call, and the store of the second lane gets none

#### Scenario: Two repositories read at the same time
- **WHEN** the read of the first repository holds its lock
- **THEN** the read of the second repository ends

### Requirement: An open issue that left the repository leaves the listing
An open issue of the snapshot that is in neither read SHALL leave the listing before a caller, the item read model or the snapshot gets it. A read that fails SHALL leave the snapshot as it was.

#### Scenario: An open issue left the repository
- **WHEN** The snapshot holds the open issues 1 and 2, and issue 1 is deleted or transferred
- **THEN** The rows of the next run, the item read model, the gauges and the snapshot hold issue 2 only

#### Scenario: The last open sub-issue left the repository
- **WHEN** The only sub-issue of the open parent 2 is deleted or transferred, and GitHub does not list parent 2 as changed
- **THEN** The next run gives parent 2 the count of the read of the open issues, so parent 2 is no tracker

#### Scenario: A page of the open issues fails
- **WHEN** The first or the second page of the read of the open issues fails
- **THEN** The run fails, and the snapshot holds each issue and the watermark that it held before

### Requirement: The roadmap jobs read through the snapshot
`devops roadmap intake` SHALL read every issue through the snapshot file `listing` of the state directory. `devops roadmap sweep` SHALL read through its own file `listing-sweep`, and `devops roadmap metrics` through its own file `listing-metrics`. Each file SHALL sit under the shared tier of `valkey-devops`, and a load SHALL give the fit copy with the newer watermark of the two.

#### Scenario: A second sweep pod
- **WHEN** a sweep pod read the open issues 1, 2 and 3, a person changes the title of issue 2 and closes issue 3, and a new sweep pod starts
- **THEN** the new pod sends one listing request with `state=open` and one with `since=<watermark>`, and its rows see issue 1 and the new title of issue 2 as the only open items

#### Scenario: A file for each job
- **WHEN** `devops roadmap sweep` and `devops roadmap metrics` each run for one repository
- **THEN** the state directory holds the snapshot of the repository in `listing-sweep` and in `listing-metrics`

#### Scenario: The newer copy of the two tiers
- **WHEN** The process holds no snapshot, the snapshot file of a job has the watermark 09:00, and the shared tier keeps a fit snapshot of the public repository with the watermark 10:00
- **THEN** The job sends the listing request with `since=` the watermark 10:00

### Requirement: The intake step reads through the store that it is given
`devops roadmap step intake` SHALL open its store with the listing of `intake_listing()`, in batch mode and in scoped mode. `run_intake_step` SHALL read through the store that it is given, so a pass whose store has a fit snapshot, local or shared, keeps the watermark of that snapshot.

#### Scenario: A scoped intake with a kept snapshot
- **WHEN** a store keeps a snapshot of 250 items, and `run_intake_step` runs with `item_number` 251
- **THEN** the pass sends one listing request with `state=open` and one with `since=<watermark>`, and places issue 251

#### Scenario: The command opens its store
- **WHEN** `devops roadmap step intake` runs, with `--item 1` or without it
- **THEN** it opens one store, and the listing of that store is the listing of `intake_listing()`

### Requirement: A sweep uses its snapshot under the sweep lock
Where a roadmap state store is configured, a sweep SHALL read and write the file of a repository only while it holds the sweep lock of that repository.

#### Scenario: Another sweep holds the lock
- **WHEN** a sweep starts for a repository whose sweep lock another sweep holds
- **THEN** the sweep sends no GitHub request, and it reads and writes no snapshot file

### Requirement: One lookup for each job record key
A read of a job record, from the snapshot or from an issue body, SHALL find the enum of each key with one lookup, whatever the number of enums is. It SHALL NOT call an enum that does not hold the key. No two enums SHALL hold the same key text. The JSON of a record SHALL give the same record when it is read again.

#### Scenario: A full record is read
- **WHEN** a record that holds each known key is read from JSON and made into an item
- **THEN** no enum gets a key that it does not hold, and each key is the member of its own enum

#### Scenario: Two enums hold the same key text
- **WHEN** a second enum gets a key text that another enum holds
- **THEN** the unit test of the record keys fails and names the key
