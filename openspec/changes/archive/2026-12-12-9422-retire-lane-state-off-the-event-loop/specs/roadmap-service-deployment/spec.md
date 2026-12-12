## MODIFIED Requirements

### Requirement: One pod of the Service holds the rows
Only the pod that holds the Lease `roadmap-service-rows` (`coordination.k8s.io/v1`) SHALL read the state files of the rows, in a worker thread so that the event loop keeps answering the probes, and run the workers and the poll after the read. A pod that waits for the Lease SHALL keep each delivery in its lane queues until it takes the Lease. A pod SHALL give the Lease back after its drain, and a holder that is killed SHALL lose it after its `leaseDurationSeconds`.

#### Scenario: A pod waits while the holder drains
- **WHEN** a pod holds the Lease and drains, and another pod is ready
- **THEN** the other pod takes deliveries and runs no round, and it takes the Lease only after the holder gives it back

#### Scenario: The holder is killed
- **WHEN** the holder stops with no release
- **THEN** the other pod takes the Lease at its first try after `leaseDurationSeconds` from its first read of the holder, and not before

#### Scenario: The holder cannot renew the Lease
- **WHEN** no renewal works for the renew deadline
- **THEN** the pod stops its workers and its poll, cuts the budget, and `/healthz` fails

#### Scenario: The state read blocks
- **WHEN** the pod takes the Lease and its read of the state, with the removal of the clones of retired lanes, takes tens of seconds
- **THEN** the read runs in a worker thread, `/healthz` and `/readyz` answer while it runs, and the workers and the poll start only after it returns
