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

### Requirement: Signed issues deliveries remove the item hash
The webhook router MUST remove the item hash `roadmap:v1:item:<owner>/<name>:<n>` from
`roadmap_state_tier()` for each signed `issues` delivery that carries an issue with no pull request
marker, with no GitHub request, and MUST NOT write a hash record from the payload. The open
set MUST follow the payload: it holds the number of an open issue, and not the number of an issue
that is closed or that left the repository. The next listing round MUST write the hash of an open
issue again.

#### Scenario: A labeled delivery removes the item hash
- **WHEN** the read model holds a complete item hash of an open item, with a milestone, a parent, a
  creation time and a sub-issue count, and a signed `issues` `labeled` delivery arrives for that
  item
- **THEN** the item hash holds no field, the open set holds the number, and no GitHub request is
  sent

#### Scenario: An own-write delivery removes the item hash
- **WHEN** the read model holds a complete item hash of an open item, and a signed `issues`
  `labeled` delivery whose sender is the bot of the App arrives for that item
- **THEN** the item hash holds no field, the open set holds the number, the route answers 200 with
  no Workflow, and no GitHub request is sent

#### Scenario: A deleted delivery takes the number out of the open set
- **WHEN** the read model holds the item hash and the open number of an item, and a signed `issues`
  `deleted` delivery arrives for that item
- **THEN** the item hash and the number in the open set are gone

#### Scenario: A closed delivery takes the number out of the open set
- **WHEN** the read model holds the item hash and the open number of an item, and a signed `issues`
  `closed` delivery with the state `closed` arrives for that item
- **THEN** the item hash and the number in the open set are gone

#### Scenario: An opened delivery puts the number into the open set
- **WHEN** the read model holds no key of an issue, and a signed `issues` `opened` delivery arrives
  for it
- **THEN** the open set holds the number, and the item hash holds no field

#### Scenario: A listing round after a delivery writes the item again
- **WHEN** a delivery removed the item hash and the next listing round writes the open items
- **THEN** the item hash holds the fields of the listing record of that item, with a TTL of 86400 s

#### Scenario: A delivery of a pull request
- **WHEN** a signed `issues` delivery arrives whose issue carries a pull request marker
- **THEN** the read model keeps each key
