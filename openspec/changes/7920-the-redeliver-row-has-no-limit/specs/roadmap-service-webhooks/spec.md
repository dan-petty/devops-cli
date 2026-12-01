## ADDED Requirements

### Requirement: A redeliver round caps its POST attempts
A redeliver round SHALL send at most 40 POST requests to `/app/hook/deliveries/{id}/attempts`, and SHALL choose pending guids by the oldest last attempt time, then by the oldest delivery ID.

#### Scenario: A round with more pending guids than the cap
- **WHEN** The ledger holds 100 pending guids with no accepted record and the fake session accepts each POST.
- **THEN** The fake session records 40 POST requests to the attempts path and 60 pending guids still have no last attempt time.

#### Scenario: The cap rotates over the pending set
- **WHEN** The ledger holds 60 pending guids with a last attempt time of 10:00 and 40 pending guids with a last attempt time of 09:00.
- **THEN** The round sends POSTs for the 40 guids with the time 09:00, oldest delivery ID first.

### Requirement: A redeliver round reads the backlog with a page cap and a stored cursor
A redeliver round SHALL read list pages from the stored page cursor until it reads an entry at or below the delivery cursor or older than 3 days. It SHALL read at most 12 pages. At that cap it SHALL store the next page cursor and keep the delivery cursor. When the scan ends it SHALL set the delivery cursor to the newest delivery ID of the scan and clear the page cursor.

#### Scenario: A backlog larger than the page cap
- **WHEN** The delivery cursor is 1000 and 1,300 newer deliveries span 13 pages of 100 entries, each page with a Link header.
- **THEN** The round sends 12 GET requests, stores the page cursor for page 13, and keeps the delivery cursor at 1000.

#### Scenario: A long stop leaves 1,000 newer deliveries
- **WHEN** The delivery cursor is 1000, 1,000 newer deliveries fill 10 pages, and page 11 holds delivery 1000.
- **THEN** The round sends 11 GET requests, records all 1,000 deliveries as pending, sets the delivery cursor to the newest delivery ID, and clears the page cursor.

### Requirement: A redeliver scan keeps the newest success of each guid
A redeliver round SHALL keep the newest success time of each guid in the ledger until the scan ends. It SHALL treat a guid as pending only when its newest failure is later than its newest success.

#### Scenario: An older success does not clear a newer failure
- **WHEN** The ledger holds a pending failure for a guid at 10:05 and a later page lists a success for the same guid at 10:00.
- **THEN** The guid stays pending.

#### Scenario: A newer success is not undone by an older failure on a later round
- **WHEN** Round one lists a success for a guid at 10:05 on page 12 and stores a page cursor, and round two lists a failure for the same guid at 10:00 on page 13.
- **THEN** The guid is not pending after round two and the round sends no POST for it.

### Requirement: A redeliver round records each accepted attempt
The redeliver row SHALL record each 2xx POST acceptance in the ledger and SHALL save the ledger after each POST and before it sends the next POST. It SHALL send no other POST for that guid before GitHub lists a newer delivery for the guid or the guid passes the 3-day age limit, and it SHALL clear the accepted record when GitHub lists a delivery for the guid with a later delivery time.

#### Scenario: An accepted attempt waits for the GitHub result
- **WHEN** A round accepts the POST for a guid and the next list holds no newer entry for that guid.
- **THEN** The next round sends no POST for that guid and the ledger keeps the accepted record.

#### Scenario: GitHub records a newer failed attempt
- **WHEN** The accepted record has delivery time 10:00 and the next list holds a failed delivery for the same guid at 10:05.
- **THEN** The ledger clears the accepted record and the round sends one POST for the guid.

#### Scenario: A rate limit ends a round after accepted attempts
- **WHEN** The fake session accepts 39 POSTs and then raises `GitHubRateLimitError` on the 40th.
- **THEN** The ledger holds 39 accepted records and the next round sends no POST for those 39 guids.

## MODIFIED Requirements

### Requirement: Redeliver failed App webhook deliveries via App JWT
The `redeliver` status-lane row SHALL list `/app/hook/deliveries` with an App JWT, keep a cursor and pending `guid` entries in `redeliver.json` for up to 3 days, clear a `guid` on a later 2xx attempt, and ask for redelivery of each other pending `guid` within the caps of a round. Only the row of the first repository of the service repository list SHALL ask. Each attempt SHALL carry an App JWT signed after its wait.

#### Scenario: Failed delivery retried until later 2xx or 3-day expiry
- **WHEN** `GET /app/hook/deliveries` returns a failed `guid` younger than 3 days with no later 2xx attempt
- **THEN** `redeliver_failed_deliveries` sends one `POST /app/hook/deliveries/{delivery_id}/attempts` with `Authorization: Bearer <jwt>`, keeps it in `redeliver.json` across cursor advances, and drops it once a 2xx attempt arrives or after 3 days

#### Scenario: One round for each App
- **WHEN** the redeliver row runs for each repository of the service repository list
- **THEN** each pending delivery gets one attempt in total, and only the first repository writes the ledger, from the cursor and pending entries that its file already holds

#### Scenario: A round outlives one JWT
- **WHEN** the attempts of a round, or the wait before a resend, last longer than the life of one App JWT
- **THEN** each attempt carries a JWT that has not expired

#### Scenario: One attempt is refused
- **WHEN** GitHub answers one attempt with HTTP 422
- **THEN** the row asks for each other pending delivery, keeps each one pending, and then fails with that refusal, which is no refused identity

#### Scenario: Identity refused or rate limited
- **WHEN** GitHub answers an attempt with HTTP 401, or with a rate limit that outlasts the resends
- **THEN** the round sends no attempt for another delivery
