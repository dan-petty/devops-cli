## ADDED Requirements

### Requirement: A redeliver row bounds the attempts of one guid
The `redeliver` row SHALL send at most 5 POST requests to `/app/hook/deliveries/{id}/attempts` for one `guid`, counted across each newer failed delivery of that `guid`, and SHALL save the ledger after each POST.

#### Scenario: A guid at the attempt cap with a newer failed entry
- **WHEN** The ledger holds 5 redelivery attempts for one guid and GitHub lists a newer failed delivery of that guid
- **THEN** The row sends no redelivery request for that guid

#### Scenario: A restart after the row reached the cap
- **WHEN** The Service restarts after the row reached the cap for one guid and GitHub lists a newer failed delivery of that guid
- **THEN** The row reads the count from the ledger and sends no redelivery request for that guid

### Requirement: A redeliver row keeps the attempt count of a guid across its newer failed deliveries
The `redeliver` row SHALL keep the per-guid attempt count when it replaces the pending entry of a `guid` with a newer failed delivery of that `guid`.

#### Scenario: A newer failed entry of a guid with three attempts
- **WHEN** GitHub lists a newer failed delivery of a guid that holds 3 attempts
- **THEN** The row keeps the 3 attempts and records the attempt for the newer delivery as the fourth

### Requirement: A redeliver row counts the age limit of a guid from its first failed entry
The `redeliver` row SHALL count the 3-day age limit of a `guid` from its first failed entry, and SHALL NOT move that time when GitHub lists a newer failed delivery of the `guid`.

#### Scenario: A newer failed entry of an old guid
- **WHEN** GitHub lists a newer failed delivery of a guid whose first failed entry is 2 days old
- **THEN** The row keeps the first failed time and does not set the guid age to 0

### Requirement: A redeliver row clears a page cursor that GitHub refuses
The `redeliver` row SHALL clear the stored page cursor and the newest scan id of the ledger when GitHub answers 404 for the list request with that cursor, and SHALL read the list again from the delivery cursor in the same round.

#### Scenario: A list request with a refused page cursor
- **WHEN** The list request with the stored page cursor answers 404
- **THEN** The row clears the page cursor and the newest scan id, and reads the list again from the delivery cursor in the same round
