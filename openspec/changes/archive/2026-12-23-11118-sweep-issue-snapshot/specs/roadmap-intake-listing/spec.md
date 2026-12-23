## REMOVED Requirements

### Requirement: The Service reads through the snapshot
**Reason**: #10978 removed the lanes of the Service. The sweep and metrics pods read the listing now.
**Migration**: The requirement "The roadmap jobs read through the snapshot" names the file of each job.

### Requirement: The incremental read sends one listing request
**Reason**: The read also gets the open issues, because no read of the changes shows an issue that left the repository.
**Migration**: The requirement "Incremental listing read" names the two reads.

## MODIFIED Requirements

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

### Requirement: Schema key of the snapshot
The snapshot SHALL hold as its schema key the first 16 hex characters of the sha256 of the JSON schema of `IssueRecord`, and not the version of devops-cli.

#### Scenario: A release that keeps the record schema
- **WHEN** devops-cli 1.0.0 kept the snapshot, and devops-cli 2.0.0 with the same `IssueRecord` reads it
- **THEN** The run sends one listing request with `state=open` and one with `since=<watermark>`

### Requirement: Dry run names both reads
`devops roadmap intake --dry-run` SHALL list the read of the open issues, the read of the changed issues and the full read, each with the condition that selects it. With `--full`, it SHALL list only the full read.

#### Scenario: The dry run without and with --full
- **WHEN** A dry run is planned without `--full`, and again with it
- **THEN** The first plan lists the open read, the changed read and then the full read, and the second lists only the full read

### Requirement: A dropped number stays out until GitHub lists it
`IncrementalListing` SHALL leave out the record of a dropped number whichever copy of the snapshot a read starts from. The number SHALL stay out until GitHub lists it as open or changed, or until the next full read.

#### Scenario: Another copy of the snapshot holds the record
- **WHEN** a round of a lane dropped the record of issue 7, and the snapshot store then gives a copy that holds issue 7 again
- **THEN** the store of the next round of that lane lists item 8 only

#### Scenario: GitHub lists the number again
- **WHEN** a round of a lane dropped the record of issue 7, and GitHub then lists issue 7 as changed since the watermark
- **THEN** the store of the next round lists the items 7 and 8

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

## ADDED Requirements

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
`devops roadmap step intake` SHALL open its store with no snapshot, so it reads the whole listing. `run_intake_step` SHALL read through the store that it is given, so a scoped pass with a store that has a snapshot keeps its watermark.

#### Scenario: A scoped intake with a kept snapshot
- **WHEN** a store keeps a snapshot of 250 items, and `run_intake_step` runs with `item_number` 251
- **THEN** the pass sends one listing request with `state=open` and one with `since=<watermark>`, and places issue 251

### Requirement: A sweep uses its snapshot under the sweep lock
Where a roadmap state store is configured, a sweep SHALL read and write the file of a repository only while it holds the sweep lock of that repository.

#### Scenario: Another sweep holds the lock
- **WHEN** a sweep starts for a repository whose sweep lock another sweep holds
- **THEN** the sweep sends no GitHub request, and it reads and writes no snapshot file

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
