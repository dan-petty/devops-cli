# project-brain/durable-entries Specification

## Purpose

The durable entries of the project brain in `valkey-roadmap`: the hash of each scope that holds them with no TTL, the caps and guards that bound each brain write, the one writer function that the accept step calls, and the hygiene that retires and deletes an entry by age.

## Requirements

### Requirement: A durable entry is one field of the hash of its scope, with schema, kind, scope, visibility, gate result, review state, origin class, validity fields and provenance
The writer function SHALL store each durable entry as one field of the hash `roadmap:v1:brain-entries:<owner>/<name>` of its repository, or of the hash `roadmap:v1:brain-entries` of the owner scope. The field name SHALL be the entry id, and the value SHALL be one JSON record with `schema`, `kind`, `scope`, `visibility`, `gate_private`, `review_state`, `origin_class`, `state`, `valid_from`, `created_at`, `updated_at` and `provenance`.

#### Scenario: One field for each entry
- **WHEN** a test accepts a proposal of a repository scope and a proposal of the owner scope through the writer function
- **THEN** the hash of the repository holds one field and the hash of the owner scope holds one field, and each value is a JSON record that holds the listed fields

### Requirement: A durable entry has no TTL and one owner
An entry field SHALL have no TTL. The accept step SHALL be the one owner that writes its content, and a restore SHALL write only the records of a snapshot.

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
No step of the brain SHALL delete or retire an entry because its `schema` is above the highest that the release reads. A proposal of such a schema SHALL get `refused:schema` and no write.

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

### Requirement: Only the accept task and a restore write durable entries, through one writer function
The function `write_entries` of `devops_cli.roadmap.brain_store` SHALL be called only by the accept step of `accept_proposals` in `devops_cli.roadmap.brain_proposals` and by the restore of `devops_cli.roadmap.brain_purge`. The function `record_deny` SHALL be called only by the accept step.

#### Scenario: Writer callers
- **WHEN** a test scans the source tree of `src/devops_cli` for calls to `write_entries` and `record_deny`
- **THEN** each call is in `_decide`, which only `accept_proposals` calls, or in `_restore_scope_entries`

### Requirement: A scope change moves the field in one transaction
The writer function SHALL move an entry whose scope changed with one `MULTI` block that holds the `HSET` of the new hash, the `HDEL` of the old hash and the `HDEL` of the proposal field.

#### Scenario: Scope change
- **WHEN** a test accepts a proposal whose scope differs from the scope of the stored entry and records the `MULTI` blocks of the client
- **THEN** one block holds the `HSET` of the new hash, the `HDEL` of the old hash and the `HDEL` of the pending hash, and the old hash no longer holds the field

### Requirement: A deny of wrong or purged refuses each rev, a deny of capacity refuses its rev, and a tombstone refuses nothing
A deny of the reason `wrong` or `purged` SHALL have no TTL and SHALL refuse each rev of the identifier. A deny of the reason `capacity` SHALL have a field TTL of 90 days and SHALL refuse the rev that it names. A deny of the reason `tombstone` SHALL have a field TTL of 30 days and SHALL refuse nothing. A curator proposal of the op `restore` SHALL pass a deny.

#### Scenario: Four deny reasons
- **WHEN** a test writes each deny reason with `record_deny`, sends a proposal for each identifier and then sends a curator proposal of the op `restore` for an identifier with a deny
- **THEN** `wrong` and `purged` refuse each rev, `capacity` refuses only its rev, `tombstone` refuses nothing, the TTL of each field is as listed, and the `restore` proposal passes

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

### Requirement: A restore writes each entry as the snapshot holds it
`restore_entries` SHALL write each entry of the snapshot that has no `purged` deny with the record that the snapshot holds: its state, its review state, its dates, its variants, its topic, its origin class and each field that this release does not name. It SHALL keep no field of the live record that the snapshot does not hold.

#### Scenario: An entry in each state
- **WHEN** a test restores an entry in each of the states `active`, `stale` and `retired`, on an empty store, on a store that holds the entry and on a store that holds the entry with wrong fields
- **THEN** the record of the live store is equal to the record of the snapshot, the pending hash holds no field, and `brain-rev` of the scope went up by 1

#### Scenario: The lifecycle after a restore
- **WHEN** a test restores an entry with an `invalid_at` of 60 days ago in the state `stale` and an entry with an `updated_at` of 60 days ago in the state `retired`, and then runs the lifecycle expiry
- **THEN** the expiry retires the first entry and deletes the second one

### Requirement: A restore deletes the live entries that the snapshot lacks, and no other field
For each scope whose entries hash is in the snapshot, `restore_entries` SHALL delete and count each live entry of the scope that this hash does not hold. It SHALL change no entry of a scope that has no hash in the snapshot. A live field whose name starts `_`, such as `_canary`, is no entry: the restore SHALL keep it and SHALL not count it.

#### Scenario: The canary and an entry that the snapshot lacks
- **WHEN** a test restores a snapshot that holds only `_canary` on a live store that holds `_canary`, a second field that starts `_`, one entry whose name holds `_canary` in the middle, and one entry of a scope with no hash in the snapshot
- **THEN** the live store holds its own two fields and the entry of the other scope, and the result counts 0 restored entries and 1 deleted entry

### Requirement: A job proposal measures only the hashes that the user sweep reads
A proposal with origin `job` SHALL measure with `MEMORY USAGE` only the pending job hash and the deny hash of the owner scope, and those two hashes and the job digest hash of each repository of `service.repos` and of its own scope. Its `total` sum SHALL be the sum of those hashes, and the fill guard of `INFO` SHALL bound the store.

#### Scenario: The measured hashes of a job proposal
- **WHEN** a test records the `MEMORY USAGE` pipeline of a job proposal for one repository of `service.repos` and for one repository that `service.repos` does not list
- **THEN** the pipeline holds `roadmap:v1:brain-pending-job:<repo>`, the deny hash and the job digest hash of each repository, and it holds no key of `roadmap:v1:brain-entries`, `roadmap:v1:brain-pending-ws` or `roadmap:v1:brain-pending-curator` for the owner scope or for a repository

#### Scenario: A job pending byte cap
- **WHEN** a test sets `DEVOPS_CLI_ROADMAP_BRAIN_PENDING_JOB_SCOPE_BYTES_MAX` to a value that one job proposal of a repository fits and two of them do not, and submits one in `run-1` and a second in `run-2` of that repository
- **THEN** the second proposal gives `refused_cap` with the reason `pending_scope_bytes`

### Requirement: A record with a note has schema 2, and each other record has schema 1
A record that names a note SHALL have schema 2 and SHALL hold the optional fields `valid_from`, `review_by` and `security`, and `repository` in `provenance`. A record with no note SHALL hold none of them and SHALL have schema 1. An entry of schema 2 SHALL keep that schema after a proposal of schema 1. `brain show` SHALL give each field of a note.

#### Scenario: Note and plain write
- **WHEN** a test accepts a note with each field and a write of `brain add` with no option of a note, and shows both
- **THEN** the first hit holds the repository, the harness, the adapter, both dates and the mark `security`, and the second hit holds the fields that it held before

### Requirement: A pending value that is no record stops no purge
`purge_entry` SHALL pass over a pending value that is no JSON object or that no parser reads, and SHALL raise nothing for it. It SHALL then delete each other pending copy of the entry, rewrite the matching job digests, write the `purged` deny and `purged_at`, and rewrite the files on disk. A pending field whose name is the purged id SHALL go with each value.

#### Scenario: A damaged value beside a copy
- **WHEN** the pending hash holds a value of `[]`, `7`, `"x"`, `null`, 5,000 digits or 200,000 levels of lists beside a copy of the entry, and a test purges the entry
- **THEN** the entry and its copy are gone, the damaged field stays, the digest does not name the entry, the deny and `purged_at` are there, and the store got `BGREWRITEAOF` and `BGSAVE`

### Requirement: A key of another type stops no purge
`purge_entry` SHALL read the types of all keys of a prefix in one round trip and SHALL pass over a key of another type than the one that the prefix holds. It SHALL write one `brain_purge_left_out` log line with the prefix and the type, and with the name only for a pending key of a known scope.

#### Scenario: A text and a list under the pending prefix
- **WHEN** a key of the pending prefix holds a text and another one a list, beside an entry, a copy and a digest, and a test purges the entry
- **THEN** the copy is gone, the digest does not name the entry, the deny and `purged_at` are there, and no log line holds the text
