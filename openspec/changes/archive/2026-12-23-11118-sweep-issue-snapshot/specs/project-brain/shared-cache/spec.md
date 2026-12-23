## MODIFIED Requirements

### Requirement: A cold process reads the shared listing snapshot
When a process has no local snapshot of a public repository and the shared tier holds a fit snapshot of it, the listing read SHALL start from the shared snapshot. It SHALL read only the open issues and the issues changed since the watermark of that snapshot. It SHALL count the full read that it saved in `devops_cli_brain_github_requests_saved_total{store="snapshot"}`.

#### Scenario: Warm shared snapshot, cold process
- **WHEN** a test saves a snapshot of 250 issues of a public repository through one `TieredSnapshotStore` on the `valkey_server` fake, and a new `TieredSnapshotStore` with an empty local directory reads the listing of that repository through `IncrementalListing` while GitHub lists 3 issues as changed
- **THEN** the read sends one listing request with `state=open` and one with `since=<watermark>`, it returns 250 issues with the new title of each changed issue, the local file holds the new snapshot, and `devops_cli_brain_github_requests_saved_total{store="snapshot"}` rises by 3

#### Scenario: The newer of the two copies
- **WHEN** the local file holds a snapshot with the watermark 09:00 and the shared tier holds one with the watermark 10:00, both with the current schema key and a full read of less than 24 hours
- **THEN** the listing read sends `since=` with the watermark 10:00
