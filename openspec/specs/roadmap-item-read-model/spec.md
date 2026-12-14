# roadmap-item-read-model Specification

## Purpose

Define the `valkey-roadmap` item read model (`roadmap:v1:item:*` hashes and atomically swapped `roadmap:v1:items:*` sets) kept current from open-item listings and signed `issues` webhook deliveries so the roadmap Service read API answers with zero GitHub requests.

## Requirements

### Requirement: Listing writes the read model to the state tier
The open-item listing SHALL write each open item hash and the set of open numbers through `roadmap_state_tier()`, with no read-model writes to `shared_cache_tier()`, no extra GitHub requests, and no issue body field.

#### Scenario: Listing round populates state tier only
- **WHEN** the listing reads open items with a state-tier Valkey client and a cache-tier Valkey client
- **THEN** the state tier holds one hash per open item (`roadmap:v1:item:<owner>/<name>:<n>`) with a 86400 s TTL and no issue body, the set `roadmap:v1:items:<owner>/<name>` holds the open numbers, the cache tier holds no read-model key, and no extra GitHub request occurs

### Requirement: Atomic open-set swap via RENAME
The listing MUST replace `roadmap:v1:items:<owner>/<name>` via `RENAME` from a temporary key starting with `roadmap:v1:items:`, leaving no temporary key and sending no `DEL` on the set key.

#### Scenario: Listing replaces the open set atomically
- **WHEN** a listing round writes a temporary set and renames it onto the open-number set
- **THEN** the set holds the current open numbers, no temporary key remains, and no `DEL` targets the set key

### Requirement: Signed issues deliveries update the item hash
The webhook router MUST update the item hash from signed `issues` deliveries (including `label.name`, state, title, `updated_at`, and record marks without body text) with no GitHub request and MUST refresh its 86400 s TTL.

#### Scenario: Labeled delivery updates the item hash
- **WHEN** a signed `issues` `labeled` delivery arrives for an open item
- **THEN** the item hash holds `label.name`, the state, the title, and `updated_at`, its TTL is refreshed to 86400 s, and no GitHub request is sent

### Requirement: Valkey errors warn once and continue
A Valkey error during a read-model write MUST log one warning line and MUST NOT interrupt the listing round or webhook delivery.

#### Scenario: Connection error during write
- **WHEN** the Valkey client raises a connection error while writing the read model
- **THEN** one warning line is logged and the listing round or webhook delivery completes normally

### Requirement: Router ACL admits read-model keys and RENAME
The `router` line of `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` SHALL grant `~roadmap:v1:item:*`, `~roadmap:v1:items:*`, and `+rename` after `+@all -@dangerous`, matching item, set, and temporary swap keys.

#### Scenario: Router ACL allows hash write and set rename
- **WHEN** Valkey evaluates the rendered `router` ACL line for read-model hash writes and set `RENAME`
- **THEN** each read-model key matches a `router` key pattern and `RENAME` succeeds while `-@dangerous` still refuses `KEYS` and `CONFIG GET`
