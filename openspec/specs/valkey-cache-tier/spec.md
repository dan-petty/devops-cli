# valkey-cache-tier Specification

## Purpose
The Valkey tier of the caches of devops-cli (the embeddings engine, the threat-intel client and the library symbol store): how a Valkey outage turns the tier off for a cooldown, and how a trial after the cooldown turns it on again.

## Requirements

### Requirement: A failed Valkey command turns the cache tier off for a cooldown
When a read or a write of the Valkey cache tier fails, the circuit breaker of the tier SHALL open. For `DEFAULT_VALKEY_CACHE_BREAKER_COOLDOWN_SECONDS` (60 s), the tier SHALL send no command to Valkey: a read SHALL be a miss, and a write SHALL NOT occur. The cache SHALL continue with its other tiers.

#### Scenario: Reads in the cooldown do not reach Valkey
- **WHEN** a read fails because Valkey is down, Valkey then holds the value of the key again, and the tier reads the key 100 times in the cooldown
- **THEN** each of the 100 reads is a miss, and a write in the cooldown is not in Valkey

#### Scenario: The embeddings engine in an outage
- **WHEN** an engine reads an embedding while Valkey is down, and in the cooldown embeds a text whose vector Valkey holds
- **THEN** the embedding provider receives both texts

#### Scenario: The threat-intel client in an outage
- **WHEN** the threat-intel client reads a record while Valkey is down, and in the cooldown looks up a domain whose record Valkey holds
- **THEN** Radar answers both lookups, and the record that Radar sent in the cooldown is not in Valkey

#### Scenario: The library symbol store in an outage
- **WHEN** the library symbol store reads a symbol while Valkey is down, and in the cooldown looks up a symbol whose signature Valkey holds
- **THEN** the local contracts answer both lookups

#### Scenario: A Valkey that refuses each connection
- **WHEN** the configured Valkey refuses each connection, and an engine embeds a text two times in the cooldown and one time after it
- **THEN** the engine embeds the three texts, and it dials Valkey one time in the cooldown and one time after it

### Requirement: A trial after the cooldown turns the cache tier on again
The first command of the tier after the cooldown SHALL be a trial, in the half-open state. A trial that succeeds SHALL close the breaker, and the tier SHALL send each later command to Valkey. A trial that fails SHALL open the breaker for one more cooldown. The tier SHALL record each change of the state of its breaker in the debug log.

#### Scenario: A trial that succeeds
- **WHEN** the cooldown has passed and Valkey is up
- **THEN** the next read gets the value from Valkey, a write after it is in Valkey, and the debug log records the changes from closed to open, from open to half-open and from half-open to closed

#### Scenario: A trial that fails
- **WHEN** the cooldown has passed and Valkey is still down
- **THEN** the trial read is a miss, a read 59 s later is a miss although Valkey is up again, a read 60 s after the trial gets the value, and the debug log records the change from half-open to open between the two changes from open to half-open

#### Scenario: Each cache comes back
- **WHEN** the cooldown after an outage has passed, Valkey is up, and it holds a vector, a threat-intel record and a symbol signature
- **THEN** the engine embeds the text with no request to the provider, the threat-intel client answers the lookup with no request to Radar, and the symbol store returns the signature from Valkey

### Requirement: A reply error does not turn the cache tier off
A reply error from a server that answers (`ValkeyCommandError`) SHALL make the read a miss, and SHALL NOT open the breaker.

#### Scenario: A read of a key that holds a list
- **WHEN** the tier reads a key that holds a list
- **THEN** the read is a miss, the next read of a string key gets its value from Valkey, and the debug log records no change of state

### Requirement: A corrupt cache entry is a miss
A threat-intel entry in Valkey that is not a valid record SHALL be a miss, and SHALL NOT turn the tier off.

#### Scenario: A corrupt threat-intel entry
- **WHEN** Valkey holds `not valid json {{` for a domain, and the threat-intel client looks up the domain
- **THEN** Radar answers the lookup, and its record replaces the corrupt entry in Valkey

### Requirement: The caches of a process share one Valkey cache tier
The embeddings engine, the threat-intel client and the library symbol store of `devops ai ingest` SHALL use one Valkey cache tier for each process, with one client, one connection pool and one circuit breaker. While Valkey is down, the process SHALL make one connection attempt in each cooldown, not one for each cache.

#### Scenario: Two engines, a Radar client and the library store
- **WHEN** a process builds two embeddings engines, a Radar client and the library store of `devops ai ingest`
- **THEN** the four caches hold the same tier

#### Scenario: A Valkey that refuses each connection
- **WHEN** the configured Valkey refuses each connection, and each of the four caches reads a key
- **THEN** each read is a miss, and the process dials Valkey one time

### Requirement: The cache tier waits a short time for a connection
The shared cache tier SHALL wait at most `DEFAULT_VALKEY_CACHE_CONNECT_TIMEOUT_SECONDS` (0.25 s) for a connection, and never longer than `valkey.timeout`. A command SHALL wait `valkey.timeout`.

#### Scenario: The default timeout
- **WHEN** `valkey.timeout` is 2.0
- **THEN** a command of the tier waits 2.0 s and a connection waits 0.25 s

#### Scenario: A timeout shorter than the default connect wait
- **WHEN** `valkey.timeout` is 0.05
- **THEN** a command and a connection of the tier each wait 0.05 s

### Requirement: A cache tier that cannot be built leaves the caches without Valkey
When the shared tier cannot be built, the process SHALL log one warning that names the cause, and each cache SHALL run with no Valkey tier.

#### Scenario: A valkey.url that is not valid
- **WHEN** `valkey.url` is `valkey://example.com:99999`, and a process builds two engines, a Radar client and the library store
- **THEN** none of the four caches has a Valkey tier, and the process logs one warning that names `valkey.url`

### Requirement: The threat-intel memory tier has a bound and an expiry
The memory tier of the threat-intel client SHALL hold at most 1,000 records, and SHALL drop the least recently used record when it is full. A record SHALL expire after the client's threat-intel TTL (`valkey.threat_intel_ttl`, or the `ttl` the client is built with), and a lookup after that SHALL ask Radar again.

#### Scenario: A record expires after the TTL
- **WHEN** a client built with a TTL of 60 s looks up a domain, the clock moves 59 s, the client looks it up again, the clock moves 1 s more, and the client looks it up a third time
- **THEN** Radar is asked on the first and the third lookup, and not on the second

#### Scenario: A full memory tier drops the least recently used record
- **WHEN** a client looks up one domain through Radar, then looks up 1,000 other domains that Radar is never asked about, then looks up the first domain again
- **THEN** Radar is asked about the first domain two times

### Requirement: The Valkey embedding key holds the request identity
The Valkey embedding cache SHALL key each vector by the provider and the model name that the embedding request sends, as the disk tier does, so a direct OpenAI request and a gateway request for one configured model use different keys.

#### Scenario: A direct OpenAI write and a gateway read
- **WHEN** a direct OpenAI engine writes the vector of a text and a gateway engine with the same configured model reads that text
- **THEN** the gateway engine gets no vector from Valkey and sends the text to the gateway

#### Scenario: A document and a query keep two keys
- **WHEN** one text is embedded as a document and as a query
- **THEN** Valkey holds two keys for the text

### Requirement: Unset valkey.url disables the shared Valkey cache tier
When `valkey.url` is unset or empty, `shared_cache_tier()` SHALL return `None` without opening a connection, logging a warning, or incrementing `devops_cli_valkey_cache_errors_total`, and tiered caches SHALL serve reads and writes from their local tiers.

#### Scenario: Shared cache tier and local tier with unset valkey.url
- **WHEN** `valkey.url` is unset and a process calls `shared_cache_tier()`, `TieredMapping` read/write, and `EmbeddingsEngine`
- **THEN** `shared_cache_tier()` returns `None`, `TieredMapping` serves from its in-memory tier, no socket connection opens, and `devops_cli_valkey_cache_errors_total` records no error

### Requirement: The cache tier warns once for each refused command

The Valkey cache tier SHALL log the first failed command of each op and error label in a process at WARNING, and the message SHALL name the op, the error label and the reply text.

#### Scenario: The first reply error of an op warns

- **WHEN** a tier whose breaker is closed sends a command on op `get` and Valkey answers with a reply error whose label is `reply` and whose text is NOPERM
- **THEN** the tier logs one WARNING record, and its message names `get`, `reply` and NOPERM

### Requirement: Later refusals of one op stay at debug

The Valkey cache tier MUST log each later failed command of the same op and error label at debug level only.

#### Scenario: The second reply error of an op is quiet

- **WHEN** the tier sends a second command on the same op that gets a reply error with the same error label
- **THEN** the tier logs no new WARNING record, and it logs one debug record for that failure

### Requirement: A refused command leaves the breaker and the counter as they are

A reply error MUST NOT open the circuit breaker of the tier, and each refused command SHALL add one to `devops_cli_valkey_cache_errors_total` with its op and error label.

#### Scenario: A reply error leaves the breaker closed

- **WHEN** a reply error goes through a tier whose breaker is closed
- **THEN** the breaker stays closed, and `devops_cli_valkey_cache_errors_total` increases by one for that op and error label
