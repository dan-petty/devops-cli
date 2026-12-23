## ADDED Requirements

### Requirement: A published release delivery makes the release_comments row due
A signed `release` `published` delivery SHALL make the row `release_comments` due in the sweep that it creates, with no wait for the interval of the row. The row SHALL read the releases from GitHub, and SHALL read no field of the delivery.

#### Scenario: The row is fresh by its interval
- **WHEN** each row is fresh by its interval, a signed `release` `published` delivery arrives, and its sweep runs
- **THEN** the sweep runs the row `release_comments` and no other row

## REMOVED Requirements

### Requirement: A published release delivery comments at once
**Reason**: The row does the same work in the sweep of the event, and `comment_one_release` is gone (#11132).
**Migration**: The requirement `A published release delivery makes the release_comments row due`.
