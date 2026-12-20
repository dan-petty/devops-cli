# project-brain/durable-entries Specification

## Purpose

The durable entries of the project brain in `valkey-roadmap`: the hash of each scope that holds them with no TTL, the caps and guards that bound each brain write, the one writer function that the accept step calls, and the hygiene that retires and deletes an entry by age.

## ADDED Requirements

### Requirement: A durable entry is one field of the hash of its scope, with schema, kind, scope, visibility, gate result, review state, origin class, validity fields and provenance
The writer function SHALL store each durable entry as one field of the hash `roadmap:v1:brain-entries:<owner>/<name>` of its repository, or of the hash `roadmap:v1:brain-entries` of the owner scope. The field name SHALL be the entry id, and the value SHALL be one JSON record with `schema`, `kind`, `scope`, `visibility`, `gate_private`, `review_state`, `origin_class`, `state`, `valid_from`, `created_at`, `updated_at` and `provenance`.

#### Scenario: One field for each entry
- **WHEN** a test accepts a proposal of a repository scope and a proposal of the owner scope through the writer function
- **THEN** the hash of the repository holds one field and the hash of the owner scope holds one field, and each value is a JSON record that holds the listed fields

### Requirement: A durable entry has no TTL and one owner
An entry field SHALL have no TTL, and the accept step SHALL be the one owner that writes it.

#### Scenario: Entry field has no expiry
- **WHEN** a test writes an entry through the writer function and reads the TTL of its field with `HTTL`
- **THEN** `HTTL` of the field and `TTL` of the hash both give -1

### Requirement: The key version of durable entries stays v1, and a record changes only by optional fields
Each key of a durable entry SHALL stay under `roadmap:v1:`, and a release SHALL change a record only by optional fields that the integer `schema` counts.

#### Scenario: A newer optional field
- **WHEN** a test writes a record with a field that this release does not name and then reads it through the reader of this release
- **THEN** the reader returns the known fields and ignores the new one, and the key still starts with `roadmap:v1:brain-entries`

### Requirement: Readers ignore unknown fields, and the writer function keeps them
The writer function SHALL merge the fields of a proposal over the old record of the entry, so a field that the writer does not name SHALL stay.

#### Scenario: Writer keeps an unknown field
- **WHEN** a test accepts a proposal over an entry whose record holds the field `x_future`
- **THEN** the new record holds `x_future` with its old value, the proposal field is gone, and one `HINCRBY roadmap:v1:brain-rev <scope> 1` ran after the batch

### Requirement: No step deletes an entry because of its schema
No step of the brain SHALL delete or retire an entry because its `schema` is above the highest that the release reads. A proposal of such a schema SHALL get `refused_schema` and no write.

#### Scenario: Newer schema stays
- **WHEN** a test runs the lifecycle expiry over a stale entry of a newer schema, and sends a proposal of a newer schema
- **THEN** the entry stays as it is, and the proposal gets the refusal `schema`

### Requirement: Each kind of brain hash stays under its count and byte budget, and the total stays under 16 MiB, measured at write with HLEN and MEMORY USAGE
A write SHALL refuse a proposal that takes a hash of the kind over its count (`HLEN`) or its byte budget (`MEMORY USAGE <key> SAMPLES 0` of the scope), and SHALL refuse it with the reason `total` when the sum of all brain hashes of `service.repos` and the owner scope passes `roadmap.brain.total_bytes_max` (16 MiB). One pipeline SHALL measure the bytes. Each cap SHALL be a setting `roadmap.brain.*` with a ceiling equal to its default.

#### Scenario: Total byte cap
- **WHEN** a test fills the entries hashes of the scopes of `service.repos` and of the owner scope past the total budget and sends a proposal
- **THEN** the result is `refused_cap` with the reason `total`, and the recorded commands hold `MEMORY USAGE <key> SAMPLES 0` for each hash in one pipeline

#### Scenario: Count cap
- **WHEN** a test fills the pending hash of a scope to its count cap and sends one more proposal
- **THEN** the result is `refused_cap` with the reason `pending_count` and the store holds no new field

### Requirement: The fill guard refuses a brain write above 70 % of maxmemory
The library SHALL read `used_memory` and `maxmemory` from `INFO` and SHALL answer `store full` for a write when the ratio is 0.70 or more.

#### Scenario: INFO case above the guard
- **WHEN** a test serves an `INFO` reply with `used_memory` of 71 % of `maxmemory` and sends a proposal
- **THEN** the result is `store full`, and the server received no `HSETEX`

### Requirement: The library refuses durable and pending writes below Valkey 9.0
The library SHALL read `valkey_version` from `INFO`, and `redis_version` when the reply has no `valkey_version`, and SHALL refuse a durable or pending write when the major version is below 9.

#### Scenario: INFO case below Valkey 9
- **WHEN** a test serves an `INFO` reply with `redis_version` 8.1.0 and no `valkey_version`, and another with `redis_version` 7.2.4 and `valkey_version` 9.2.2
- **THEN** the first proposal gets the refusal `version` and no `HSETEX` is sent, and the second proposal is written

### Requirement: Only the accept task writes durable entries, through one writer function
The function `write_entries` of `devops_cli.roadmap.brain_store` SHALL be called only by `accept_proposals` of `devops_cli.roadmap.brain_proposals`, and so SHALL `record_deny` and `lift_deny`.

#### Scenario: Writer callers
- **WHEN** a test scans the source tree of `src/devops_cli` for calls to `write_entries`, `record_deny` and `lift_deny`
- **THEN** each call is in `accept_proposals`

### Requirement: A scope change moves the field in one transaction
The writer function SHALL move an entry whose scope changed with one `MULTI` block that holds the `HSET` of the new hash, the `HDEL` of the old hash and the `HDEL` of the proposal field.

#### Scenario: Scope change
- **WHEN** a test accepts a proposal whose scope differs from the scope of the stored entry and records the `MULTI` blocks of the client
- **THEN** one block holds the `HSET` of the new hash, the `HDEL` of the old hash and the `HDEL` of the pending hash, and the old hash no longer holds the field

### Requirement: A deny of wrong or purged refuses each rev, a deny of capacity refuses its rev, and a tombstone refuses nothing
A deny of the reason `wrong` or `purged` SHALL have no TTL and SHALL refuse each rev of the identifier. A deny of the reason `capacity` SHALL have a field TTL of 90 days and SHALL refuse the rev that it names. A deny of the reason `tombstone` SHALL have a field TTL of 30 days and SHALL refuse nothing. A curator proposal of the op `restore` SHALL pass a deny, and `lift_deny` SHALL clear it.

#### Scenario: Four deny reasons
- **WHEN** a test writes each deny reason with `record_deny`, sends a proposal for each identifier and then lifts the deny
- **THEN** `wrong` and `purged` refuse each rev, `capacity` refuses only its rev, `tombstone` refuses nothing, the TTL of each field is as listed, and after `lift_deny` and for a `restore` op the proposal passes

### Requirement: A pending proposal expires by its field TTL, and no counter tracks it
`propose` SHALL write a pending proposal with `HSETEX <hash> FNX EX <ttl> FIELDS 1 <id> <json>`, with a TTL of 45 days for a workstation or curator proposal and 7 days for a job proposal, and SHALL write no counter key for pending proposals.

#### Scenario: Pending TTL
- **WHEN** a test sends a workstation proposal and a job proposal and then lists the keys of the store
- **THEN** each pending field has a TTL of its origin class, and the store holds no key of a counter of pending proposals (the only other brain keys are the windows of `brain-limits`)

### Requirement: Repair writes a canary field that a restore test reads
The repair step SHALL write the field `_canary` of the hash `roadmap:v1:brain-entries` with the schema and the time, and no reader and no lifecycle step SHALL treat it as an entry.

#### Scenario: Repair writes the canary
- **WHEN** a test runs `run_repair` in mode `on` and then a restore test reads the hash `roadmap:v1:brain-entries`
- **THEN** the hash holds the field `_canary`, and the lifecycle expiry leaves it in place

### Requirement: An entry stale for 60 days is retired, and a retired entry is deleted after 30 days
The lifecycle expiry SHALL set the state `retired` on an entry whose state is `stale` and whose `invalid_at` is 60 days old or older, and SHALL delete an entry whose state is `retired` and whose `updated_at` is 30 days old or older. It SHALL skip each decision entry.

#### Scenario: Stale and retired
- **WHEN** a test runs `_delete_stale_keys` over an entry stale for 61 days, a retired entry changed 31 days ago, a stale decision entry of 61 days and a stale entry of 59 days
- **THEN** the first entry is `retired`, the second is deleted, and the other two stay as they are
