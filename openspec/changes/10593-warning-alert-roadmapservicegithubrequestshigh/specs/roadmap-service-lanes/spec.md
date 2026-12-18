## ADDED Requirements

### Requirement: A poll gives every lane one tick time
When one poll triggers the lanes of a repository, the Service SHALL give every lane the same poll tick time as the `first_at` of its `TriggerBatch`.

#### Scenario: Poll trigger on every lane
- **WHEN** An offline test runs one poll tick for a repository with two lanes.
- **THEN** The two lane batches have the same `first_at` value.

### Requirement: Shared listing read in one poll tick
The Service SHALL send one issue-listing request for a repository in one poll tick when more than one lane reads the listing, and SHALL give the result to every lane that reads it in that tick. The shared read SHALL use the existing parsed listing snapshot of the process and the `PollCache` that the Service passes to every lane.

#### Scenario: Two lanes poll one repository in one tick
- **WHEN** An offline test makes two lanes of one repository read the issue listing in the same poll tick.
- **THEN** The fake GitHub client records one issue-listing request, and both lanes receive the same listing result.

#### Scenario: Shared read reuses existing state
- **WHEN** An offline test builds the Service lanes for one repository.
- **THEN** The test asserts that the lanes share one parsed listing snapshot and that the Service passes the same `PollCache` to every lane.

### Requirement: Poll metric counts the shared listing request
The Service SHALL count one shared issue-listing request for a repository in one poll tick under the `poll` row of `devops_cli_github_requests_total`, and SHALL NOT count one request for each lane.

#### Scenario: Shared poll metric for many lanes
- **WHEN** An offline test runs the shared poll for all lanes of one repository in one poll tick.
- **THEN** The test asserts that `devops_cli_github_requests_total` with `row="poll"` increases by one, not by the number of lanes.

### Requirement: New listing request in each poll tick
The Service SHALL send a new issue-listing request in each poll tick when a lane reads the listing, and SHALL NOT reuse an earlier tick's read.

#### Scenario: Poll in the next tick
- **WHEN** An offline test advances the clock by one poll interval after a shared listing read and a lane reads the listing.
- **THEN** The next poll tick sends one new issue-listing request and gives the new listing to each lane that reads it.
