## MODIFIED Requirements

### Requirement: The Service reads through the snapshot
The rounds of the lane that holds `intake` SHALL read every issue through the snapshot file `listing` of the state directory. Each other lane SHALL read through its own file `listing-<lane>`. Each file SHALL sit under the shared tier of `valkey-devops`, and a load SHALL give the fit copy with the newer watermark of the two. A scoped intake pass reads through the store that it is given, so a store with a snapshot keeps its watermark.

#### Scenario: A scoped intake with a kept snapshot
- **WHEN** a store keeps a snapshot of 250 items, and `run_intake_step` runs with `item_number` 251
- **THEN** the pass sends one listing request, with `since=<watermark>`, and places issue 251

#### Scenario: The store of each lane
- **WHEN** The lanes `metrics`, `retitle` and `refine` each open their store for a poll, and the process holds no snapshot of the repository
- **THEN** The store of `metrics` loads the snapshot in `listing-metrics`, the store of `retitle`, the lane that holds `intake`, the snapshot in `listing`, and the store of `refine` the snapshot in `listing-refine`, each under the shared tier

#### Scenario: A status round with a kept snapshot
- **WHEN** The lane `status` ran one round, and a second round is due
- **THEN** The second round sends one listing request, with `since=<watermark>`

#### Scenario: The newer copy of the two tiers
- **WHEN** The process holds no snapshot, the snapshot file of a lane has the watermark 09:00, and the shared tier keeps a fit snapshot of the public repository with the watermark 10:00
- **THEN** The round sends the listing request with `since=` the watermark 10:00
