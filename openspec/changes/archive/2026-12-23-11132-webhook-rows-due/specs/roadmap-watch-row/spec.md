## MODIFIED Requirements

### Requirement: Each round of the watch row reads the head branch before it takes a plan
The GraphQL query of the watch row SHALL read the head branch of each open pull request (`headRefName`). The REST round SHALL read the pull request before it takes the item of a record. The read of the plans that are no more open SHALL compare the head branch before it records `stage.ready` or sets a Status.

#### Scenario: The REST round reads a draft on the recorded branch
- **WHEN** the GraphQL quota is on hold, and the record of an open item names a green draft of the bot and its head branch
- **THEN** the row marks the draft ready

#### Scenario: A merged pull request on another branch
- **WHEN** the record of an open item names a pull request that merged and whose head branch is not the recorded branch
- **THEN** the round records no `stage.ready` for the item and sets no Status, over GraphQL and over REST

#### Scenario: A merged pull request on the recorded branch
- **WHEN** the record of an open item names a pull request that merged and whose head branch is the recorded branch
- **THEN** the round records `stage.ready` for the item

## REMOVED Requirements

### Requirement: A scoped watch round reads only the delivered pull requests
**Reason**: No scoped update runs the row, so nothing gave the numbers to `watch_round` (#11132).
**Migration**: The row reads the open pull requests at its interval of 3 minutes. The row `stage` sets the Status of an item whose delivery pull request closed (`sync_statuses`), and the event `pull_request.closed` makes that row due.
