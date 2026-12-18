## ADDED Requirements

### Requirement: A shared listing read saves the snapshot once
In one poll tick, the lane that first reads a changed shared listing SHALL save the new snapshot through its own snapshot store once, and each later lane in that tick SHALL save nothing and SHALL receive the new listing.

#### Scenario: A shared listing read sees a new issue
- **WHEN** An offline test changes the listing between two poll ticks and two lanes poll in each tick.
- **THEN** The first lane saves the new snapshot once, the second lane saves nothing, and both lanes receive the new listing.
