## MODIFIED Requirements

### Requirement: Redeliver failed App webhook deliveries via App JWT
The `redeliver` status-lane row SHALL list recent `/app/hook/deliveries` with an App JWT, keep a cursor and pending `guid` entries in `redeliver.json` for up to 3 days, clear a `guid` on a later 2xx attempt, and ask for redelivery of each other pending `guid`. The deliveries belong to the App, so only the row of the first repository of `service.repos` SHALL ask. Each attempt SHALL carry an App JWT that is signed after its wait.

#### Scenario: Failed delivery retried until later 2xx or 3-day expiry
- **WHEN** `GET /app/hook/deliveries` returns a failed `guid` younger than 3 days with no later 2xx attempt
- **THEN** `redeliver_failed_deliveries` sends one `POST /app/hook/deliveries/{delivery_id}/attempts` with `Authorization: Bearer <jwt>`, keeps it in `redeliver.json` across cursor advances, and drops it once a 2xx attempt arrives or after 3 days

#### Scenario: One round for each App
- **WHEN** the `redeliver` row runs for each repository of `service.repos`
- **THEN** each pending delivery gets one attempt in total, and only the first repository writes `redeliver.json`, from the cursor and pending entries that its file already holds

#### Scenario: A round outlives one JWT
- **WHEN** the attempts of a round, or the wait before a resend, last longer than the life of one App JWT
- **THEN** each attempt carries a JWT that has not expired

#### Scenario: One attempt is refused
- **WHEN** GitHub answers one attempt with HTTP 422
- **THEN** the row asks for each other pending delivery, keeps each one pending, and then fails with that refusal, which is no refused identity

#### Scenario: Identity refused or rate limited
- **WHEN** GitHub answers an attempt with HTTP 401, or with a rate limit that outlasts the resends
- **THEN** the round sends no attempt for another delivery
