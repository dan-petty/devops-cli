## ADDED Requirements

### Requirement: Scoped wake filter
A scoped update SHALL wake only the lanes whose `batch_keys` declare its key or whose due stamp names the job.

#### Scenario: Labeled scoped update
- **WHEN** A scoped `issues.labeled` update ends for the stage job.
- **THEN** `lanes_to_wake` returns only the lanes whose batch keys declare `issues` `labeled` or whose due stamp names the stage job.

## MODIFIED Requirements

### Requirement: The Service runs a subscribed event's scoped update on the lane of its table row
The roadmap consumer SHALL run each subscribed event that `scoped_update_of` matches on the lane of its row (`lane_of_row`), when the delivery names an issue, pull request, or release, without queueing unscoped full rounds (`lane=None`). Other non-scoped events wake only lanes whose `batch_keys` declare them (or all configured lanes individually for removed-issue deliveries).

#### Scenario: A subscribed issues delivery runs on the triage lane
- **WHEN** a signed delivery of `issues` `opened`, `edited` or `reopened` with an issue number arrives, and the Service runs the default lanes
- **THEN** the Service runs the scoped update on the worker of the lane `intake`, and queues no full round on another lane

#### Scenario: A subscribed pull request delivery runs on the status lane
- **WHEN** a signed delivery of `pull_request` `synchronize` names pull request 42, and the Service runs the default lanes
- **THEN** the Service runs the scoped watch round on the worker of the lane `status`, and queues no full round on another lane

#### Scenario: An unscopeable event keeps a whole-round hint
- **WHEN** a signed delivery of `issues` with an action that is not in `SCOPED_UPDATES`, or a delivery that names no issue number, no pull request number and carries no release, arrives
- **THEN** the Service enqueues triggers only on lanes whose `batch_keys` declare that key (or no lane when unrouted) with explicit lane names

### Requirement: An edit of an Item wakes the other lanes
After the scoped update of an `issues` `edited` delivery, the Service SHALL enqueue `("webhook", "issues", "edited")` with the issue subject on the lanes filtered by `lanes_to_wake` (`retitle`, `refine`, and any lane sharing them when grouped), and no other lane.

#### Scenario: An edit of an issue that holds a priority label
- **WHEN** a signed `issues` `edited` delivery names an open issue with the label `priority/p2-medium`, and the scoped intake writes nothing
- **THEN** the lanes of `refine` and `retitle` run a round in which their row is due, and neither `intake` nor `metrics` receives a trigger

#### Scenario: An edit when intake shares its lane
- **WHEN** `service.lanes` is `{model: [intake, refine]}`, and a signed `issues` `edited` delivery names an open issue
- **THEN** the scoped update runs on `model`, and then `model` and `retitle` get the trigger with the issue subject while unrelated lanes stay idle

### Requirement: A critical placement wakes the other lanes
After a scoped update that places a critical fix or a P0 item, the Service SHALL enqueue the delivery key with the issue subject on lanes woken by `lanes_to_wake` (`refine` via `refine_due`, including any lane grouped with `intake`).

#### Scenario: An opened issue that intake places as a P0 item
- **WHEN** a signed `issues` `opened` delivery names an issue that the scoped intake places as a P0 item
- **THEN** `schedule.json` holds a `refine_due` stamp, the lane of `refine` runs a round where `refine` is due, and unrelated lanes receive no trigger
