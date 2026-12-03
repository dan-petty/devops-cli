## MODIFIED Requirements

### Requirement: The Service reads through the snapshot
The rounds of the lane that holds `intake` and the scoped intake of each delivery SHALL read every issue through the snapshot file `listing` of the state directory. Each other lane SHALL read through its own file `listing-<lane>`. Each file SHALL sit under the shared tier of `valkey-devops`, and a load SHALL give the fit copy with the newer watermark of the two.

#### Scenario: A scoped intake with a kept snapshot
- **WHEN** The Service keeps a snapshot of 250 items, and a delivery says that issue 251 opened
- **THEN** The scoped intake sends one listing request, with `since=<watermark>`, and places issue 251

#### Scenario: The store of each lane
- **WHEN** The lanes `metrics`, `intake` and `refine` each open their store for a poll, and the process holds no snapshot of the repository
- **THEN** The store of `metrics` loads the snapshot in `listing-metrics`, the store of `intake` the snapshot in `listing`, and the store of `refine` the snapshot in `listing-refine`, each under the shared tier

#### Scenario: A status round with a kept snapshot
- **WHEN** The lane `stage_ready` ran one round, and a second round is due
- **THEN** The second round sends one listing request, with `since=<watermark>`

#### Scenario: The newer copy of the two tiers
- **WHEN** The process holds no snapshot, the snapshot file of a lane has the watermark 09:00, and the shared tier keeps a fit snapshot of the public repository with the watermark 10:00
- **THEN** The round sends the listing request with `since=` the watermark 10:00

## ADDED Requirements

### Requirement: The lanes of a process share one parsed snapshot
The lanes of one process SHALL share one parsed snapshot of each repository. A read SHALL start from the snapshot that a listing of the process loaded or kept, and SHALL load from its store only when the process holds none. A read that changes no record and no watermark SHALL write no snapshot file. The reads of one repository SHALL run one after the other, and the reads of two repositories SHALL NOT wait for each other.

#### Scenario: A second lane reads the same repository
- **WHEN** one lane read the repository, and another lane with its own store reads it again with no change
- **THEN** the store of the second lane gets no `load` call and no `save` call, and the records are the same objects as those of the first read

#### Scenario: A quiet repository keeps its shared tier
- **WHEN** a read changes nothing, and the store of its lane has a shared tier
- **THEN** the store gets one `refresh` call and no `save` call, so the shared tier checks the visibility of the repository and renews its copy

#### Scenario: A changed record is saved once
- **WHEN** a read returns one changed record, and a second lane then reads the same change
- **THEN** the store of the first lane gets one `save` call, and the store of the second lane gets none

#### Scenario: Two repositories read at the same time
- **WHEN** the read of the first repository holds its lock
- **THEN** the read of the second repository ends
