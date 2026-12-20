# project-brain/proposals Specification

## Purpose

The pending brain proposals that an agent writes through the brain command group or the MCP brain domain, and the accept step of the brain upkeep that refuses or accepts each one with a reason in the brain events.

## Requirements

### Requirement: A proposal records its author, time, sources and scope
A brain proposal SHALL be one field of the pending hash of its origin class. Its record SHALL hold its id, identifier, rev, op, kind, title and body, its author (the client of the caller), the time it was written, its sources and the scope of its repository or of the owner. The field SHALL have a TTL.

#### Scenario: Write a proposal
- **WHEN** a test runs the brain add command with `--json` over the Valkey fake and one source link
- **THEN** the pending hash `roadmap:v1:brain-pending-ws:<owner>/<name>` holds one field whose record has the author `ws-1`, a time, the source link and the scope of the repository, and the field has a TTL

### Requirement: The accept step refuses an unsourced proposal with a reason
The accept step SHALL refuse a pending proposal of the ops `add` and `update` that has no source, SHALL delete its pending field and SHALL return the refusal with the reason `the proposal names no source`.

#### Scenario: Upkeep refuses an unsourced proposal
- **WHEN** a test runs the accept step on a pending proposal with no source
- **THEN** the decision is `refused` with that reason, the pending field is gone, and no entry is written

### Requirement: An accepted proposal gets its durable copy
The accept step SHALL write an accepted proposal of the ops `add` and `update` as an entry of the hash `brain-entries` of its scope through the writer function, with its links and with `review_state` `pending_review` and `visibility` `private`, and SHALL delete its pending field in the same transaction.

#### Scenario: Upkeep accepts a sourced proposal
- **WHEN** a test runs the accept step on a pending proposal with one source link
- **THEN** the decision is `accepted`, the entry field holds the body and the link, the entry field has no TTL, and the pending field is gone

### Requirement: A brain write refuses a secret
`propose` MUST refuse a proposal whose title, body, source or topic key the privacy gate refuses (`devops_cli.roadmap.brain_gate`), MUST name the rule of the gate and never the value, and MUST write no key.

#### Scenario: Add with an access key id
- **WHEN** a test runs the brain add command with a body that holds an access key id in the documented example form, which the test builds at run time, and `propose` with an email address in the title
- **THEN** the command exits nonzero with the rule `secret`, the call refuses with the rule `email`, no output holds a part of the value, and the Valkey fake holds no pending field

### Requirement: A decision entry is a claim and never a rule
An entry of the kind `decision` SHALL be a claim with links. No gate, digest or prompt SHALL use it as a rule, and it SHALL carry the path of its record on GitHub only in the field `recorded_in`.

#### Scenario: A decision entry stays a claim
- **WHEN** a test accepts a proposal of the kind `decision`
- **THEN** the entry record has the kind `decision` and `review_state` `pending_review`, and no field of the record marks it as a rule

### Requirement: No brain run retires, supersedes or merges a decision entry
`propose` SHALL refuse a curator op `retire`, `supersede` or `merge` on a decision entry with the rule `decision`, `write_entries` SHALL raise an error for such a change, and the lifecycle expiry and `_merge_insights_by_jaccard` SHALL skip each decision entry.

#### Scenario: Hygiene sees a decision entry
- **WHEN** a test sends the curator op `retire` for a decision entry, runs the lifecycle expiry over a stale decision entry and runs `_merge_insights_by_jaccard` over two decision entries with equal links
- **THEN** the proposal gets the refusal `decision`, the decision entry stays as it is, and the merge reports no decision entry

### Requirement: The proposal id is a hash of the scope, the identifier and the rev
The proposal id SHALL be the first 16 hex characters of the hash of the scope, the identifier and the rev. The id SHALL not depend on the time, the title or the name of a person, and two sends of the same text with the same scope and identifier SHALL give one id and one pending field.

#### Scenario: Two identical sends
- **WHEN** a test sends the same text twice with the same scope and identifier
- **THEN** both calls give one proposal id, the first gives `pending` and the second gives `known:pending`, and the store holds one pending field

### Requirement: A known rev in any state answers known and counts against no cap
A proposal whose scope, identifier and rev are held as a pending proposal, an active, stale, retired or superseded entry SHALL get the answer `known:<state>` and SHALL charge no rate, count or byte cap.

#### Scenario: Known rev after accept
- **WHEN** a test sends a proposal, accepts it, and sends the same text again with the windows of `limits` and the counts of the hashes recorded before and after
- **THEN** the second call gives `known:accepted`, and the windows and the counts are as before

### Requirement: A job proposal names a topic key and adds its run to a variant of the topic
A job proposal SHALL name a topic key from the closed set `check:<id>`, `test:<node id>`, `tool:<purl>`, `path:<repository path>` or `items:<sorted item numbers>`. A job proposal for a topic that a pending proposal holds SHALL add its run uid to the variant with the same rev, or SHALL add a new variant, and a topic SHALL hold at most 3 variants.

#### Scenario: Fourth variant
- **WHEN** a test sends 4 job proposals with 4 different bodies for one topic from 4 runs
- **THEN** the pending record holds 3 variants, the fourth run joins an existing variant, and the pending hash holds one field for the topic

### Requirement: Each origin class writes only its kinds, scopes and ops, into its own pending hash and limits prefix
Each origin class SHALL write only the kinds, scopes and ops of its row of the rights table, into its own pending hash and under its own limits prefix. A request outside its row SHALL get the refusal `rights`, and the origin class of a record SHALL come from the caller.

#### Scenario: Workstation and job origins
- **WHEN** a test sends a request as `ws-1` and as a job for each op, kind and scope of the table, and a request that claims another origin class than its caller
- **THEN** the workstation request lands in `brain-pending-ws`, the job request lands in `brain-pending-job:<scope>`, the origin class of each record is the one of the caller, and each other request gets the refusal `rights`

#### Scenario: The rows of the table
- **WHEN** a test reads the rights table of `brain_store`
- **THEN** a workstation row holds the ops `add`, `update`, `tombstone`, `stale`, `wrong` and `confirm` for the scopes of `service.repos` and the owner scope, `confirm` only on its own entries, and the prefix `brain-limits:ws`; a job row holds the ops `add` and `wrong` for the kinds `insight` and `lesson` in the repository of its run, and the prefix `brain-limits:job`; and a curator row holds each op, with the hash `brain-pending-curator`

### Requirement: A failed proposal write is an error to the writer
A proposal write that the store does not take SHALL raise `BrainStoreError`, and no path of `propose` or of the writer function SHALL return `None` or a success for it.

#### Scenario: Store does not answer
- **WHEN** a test makes the Valkey fake fail the write of `propose` and the call of `write_entries`
- **THEN** each call raises `BrainStoreError` with the command name and no value

### Requirement: A url link of a job entry is stored unchecked, and other url links get a HEAD to an allowed host
A `url:` link of a job entry SHALL get `checked: false` and no request. A `url:` link of another origin to a host of `roadmap.brain.url_hosts` SHALL get one `HEAD` through `devops_cli.http.entry` at the level `public` with no redirect to another host, and a link to another host SHALL get no request.

#### Scenario: Link checks
- **WHEN** a test checks a job link and a workstation link on a fake HTTP edge, and a link whose host answers with a redirect to another host
- **THEN** the job link has `checked: false` and no request, the workstation link gets one `HEAD` to the allowed host and `checked: true`, and the redirect is refused with `checked: false`
