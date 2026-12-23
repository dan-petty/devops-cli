## REMOVED Requirements

### Requirement: The Service reads through the snapshot
**Reason**: #10978 removed the lanes of the Service. The sweep and metrics pods read the listing now.
**Migration**: The requirement "The roadmap jobs read through the snapshot" names the file of each job.

## ADDED Requirements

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
- **THEN** the pass sends one listing request, with `since=<watermark>`, and places issue 251

### Requirement: A sweep uses its snapshot under the sweep lock
A sweep SHALL read and write the file of a repository only while it holds the sweep lock of that repository.

#### Scenario: Another sweep holds the lock
- **WHEN** a sweep starts for a repository whose sweep lock another sweep holds
- **THEN** the sweep sends no GitHub request, and it reads and writes no snapshot file

### Requirement: A sweep finds the open items that left the repository
Before its rows run, a sweep SHALL read the open issues of GitHub one time, and SHALL read by its number each open item of its snapshot that is not in them.

#### Scenario: A deleted or transferred issue
- **WHEN** a sweep pod keeps the open items 1 and 2, issue 1 is deleted or transferred, and two new sweep pods run one after the other
- **THEN** the rows of the two pods see item 2 only, and the two pods send one read of issue 1 in total

### Requirement: A drop leaves the kept snapshot at once
When the store drops the record of a number, and the snapshot that the process holds has the record, `IncrementalListing` SHALL save the snapshot without that record before the drop returns.

#### Scenario: The next pod does not list an issue that left
- **WHEN** the snapshot file holds the open items 7 and 8, issue 7 is transferred, a process lists its items and then reads item 7 by its number, and a new process lists its items
- **THEN** the first process lists the items 7 and 8, and the new process lists item 8 only
