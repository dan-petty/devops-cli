## REMOVED Requirements

### Requirement: A failed Valkey command turns the cache tier off for a cooldown
**Reason**: The library symbol store is removed with `devops ai ingest` (#8437).
**Migration**: Replaced by `Failed Valkey command turns the cache tier off for a cooldown`.

### Requirement: The caches of a process share one Valkey cache tier
**Reason**: The library symbol store is removed with `devops ai ingest` (#8437).
**Migration**: Replaced by `Caches of a process share one Valkey cache tier`.

## ADDED Requirements

### Requirement: Failed Valkey command turns the cache tier off for a cooldown
When a read or a write of the Valkey cache tier fails, the circuit breaker SHALL open for `DEFAULT_VALKEY_CACHE_BREAKER_COOLDOWN_SECONDS` (60 s). During the cooldown, the tier SHALL send no command to Valkey: reads SHALL miss, writes SHALL NOT occur, and each cache SHALL continue with its other tiers.

#### Scenario: Reads in the cooldown do not reach Valkey
- **WHEN** a read fails because Valkey is down, Valkey then holds the value of the key again, and the tier reads the key 100 times in the cooldown
- **THEN** each of the 100 reads is a miss, and a write in the cooldown is not in Valkey

#### Scenario: The embeddings engine in an outage
- **WHEN** an engine reads an embedding while Valkey is down, and in the cooldown embeds a text whose vector Valkey holds
- **THEN** the embedding provider receives both texts

#### Scenario: The threat-intel client in an outage
- **WHEN** the threat-intel client reads a record while Valkey is down, and in the cooldown looks up a domain whose record Valkey holds
- **THEN** Radar answers both lookups, and the record that Radar sent in the cooldown is not in Valkey

#### Scenario: A Valkey that refuses each connection
- **WHEN** the configured Valkey refuses each connection, and an engine embeds a text two times in the cooldown and one time after it
- **THEN** the engine embeds the three texts, and it dials Valkey one time in the cooldown and one time after it

### Requirement: Caches of a process share one Valkey cache tier
The embeddings engine and the threat-intel client SHALL share one Valkey cache tier for each process, with one client, one connection pool and one circuit breaker. While Valkey is down, the process SHALL make one connection attempt in each cooldown.

#### Scenario: Two engines and a Radar client
- **WHEN** a process builds two embeddings engines and a Radar client
- **THEN** the three caches hold the same tier

#### Scenario: A Valkey that refuses each connection
- **WHEN** the configured Valkey refuses each connection, and each of the three caches reads a key
- **THEN** each read is a miss, and the process dials Valkey one time

## MODIFIED Requirements

### Requirement: A trial after the cooldown turns the cache tier on again
The first command of the tier after the cooldown SHALL be a trial, in the half-open state. A trial that succeeds SHALL close the breaker, and the tier SHALL send each later command to Valkey. A trial that fails SHALL open the breaker for one more cooldown. The tier SHALL record each change of the state of its breaker in the debug log.

#### Scenario: A trial that succeeds
- **WHEN** the cooldown has passed and Valkey is up
- **THEN** the next read gets the value from Valkey, a write after it is in Valkey, and the debug log records the changes from closed to open, from open to half-open and from half-open to closed

#### Scenario: A trial that fails
- **WHEN** the cooldown has passed and Valkey is still down
- **THEN** the trial read is a miss, a read 59 s later is a miss although Valkey is up again, a read 60 s after the trial gets the value, and the debug log records the change from half-open to open between the two changes from open to half-open

#### Scenario: Each cache comes back
- **WHEN** the cooldown after an outage has passed, Valkey is up, and it holds a vector and a threat-intel record
- **THEN** the engine embeds the text with no request to the provider, and the threat-intel client answers the lookup with no request to Radar

### Requirement: A cache tier that cannot be built leaves the caches without Valkey
When the shared tier cannot be built, the process SHALL log one warning that names the cause, and each cache SHALL run with no Valkey tier.

#### Scenario: A valkey.url that is not valid
- **WHEN** `valkey.url` is `valkey://example.com:99999`, and a process builds two engines and a Radar client
- **THEN** none of the three caches has a Valkey tier, and the process logs one warning that names `valkey.url`
