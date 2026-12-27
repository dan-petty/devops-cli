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
`propose` SHALL refuse a curator op `retire`, `supersede` or `merge` that names the kind `decision` or a decision entry with the rule `decision`. `write_entries` SHALL raise an error for such an op of the kind `decision` and SHALL refuse one whose stored entry is a decision, with the rule `decision` and no write. The lifecycle expiry and `_merge_insights_by_jaccard` SHALL skip each decision entry.

#### Scenario: Hygiene sees a decision entry
- **WHEN** a test sends the curator op `retire` for a decision entry, runs the lifecycle expiry over a stale decision entry and runs `_merge_insights_by_jaccard` over two decision entries with equal links
- **THEN** the proposal gets the refusal `decision`, the decision entry stays as it is, and the merge reports no decision entry

#### Scenario: The entry became a decision after the verdict
- **WHEN** a test sends the curator op `retire` for an insight, makes the stored entry a decision with the same rev, and runs the accept step
- **THEN** the verdict is refused with the rule `decision`, and the entry stays as it is

### Requirement: A client names the docs line of its decision entry
`devops brain update <id> --recorded-in <path: link>` SHALL send the op `record` with no text. The accept step SHALL set `recorded_in` of the entry and change no other field, but a link of a private place SHALL also make the entry private. `propose` and the accept step SHALL refuse a record of another client with the rule `rights` and one of another kind with `kind`. A value that is no `path:` link SHALL exit with code 2, and the accept step SHALL refuse it with `link`.

#### Scenario: A recorded claim leaves the count
- **WHEN** a workstation pushes two decision notes, sends `--recorded-in path:docs/adr/0001.md` for one of them, runs the accept step and pushes the unchanged notes again
- **THEN** the entry has this `recorded_in` and its other fields are as before, `unrecorded_decisions` goes from 2 to 1, and the second push sends nothing

#### Scenario: An entry of another client and of another kind
- **WHEN** a test sends a record for a decision of another client and for an insight of its own client
- **THEN** the answers are the refusals `rights` and `kind`, and the pending hash is empty

#### Scenario: The entry changes while the record waits
- **WHEN** the entry gets another kind or another client, or goes away, after `propose` took the record
- **THEN** the accept step refuses the record with its rule, deletes the pending field and leaves the entry as it is

#### Scenario: A direct write to the pending hash
- **WHEN** a waiting record gets a link with a line break and a second line, a `gh:` link, or two links, and the accept step runs
- **THEN** the accept step refuses it with the rule `link`, deletes the pending field and leaves the entry as it is

#### Scenario: Other values and a text
- **WHEN** a test runs the command with `docs/adr/0001.md`, with a `gh:` link, with `--recorded-in` beside `--body`, `--source` or `--title`, and with no option
- **THEN** each run exits with code 2 and sends no request

### Requirement: The proposal id is a hash of the scope, the identifier and the rev
The proposal id SHALL be the first 16 hex characters of the hash of the scope, the identifier, the rev and the names that a verdict gives (`target_rev`, `other`, `other_rev`). The id SHALL NOT depend on the time or the name of a person. It SHALL NOT depend on the title, except for a note. Two sends of the same text with the same scope and identifier SHALL give one id and one pending field.

#### Scenario: Two identical sends
- **WHEN** a test sends the same text twice with the same scope and identifier
- **THEN** both calls give one proposal id, the first gives `pending` and the second gives `known:pending`, and the store holds one pending field

#### Scenario: One verdict on two texts
- **WHEN** a test sends the curator op `approve` for one entry two times with one `target_rev`, and once with another
- **THEN** the first two sends give one id, and the third gives another id

### Requirement: A known rev in any state answers known and counts against no cap
A workstation or curator proposal whose scope, identifier and rev are held as a pending proposal, an active, stale, retired or superseded entry SHALL get the answer `known:<state>` and SHALL charge no rate, count or byte cap. A job proposal SHALL get `known:pending` from `roadmap:v1:brain-pending-job*` only and SHALL read no key of `roadmap:v1:brain-entries*`. The rev of an entry that a tombstone ended, or that a pending tombstone names, SHALL NOT be known.

#### Scenario: Known rev after accept
- **WHEN** a test sends a proposal, accepts it, and sends the same text again with the windows of `limits` and the counts of the hashes recorded before and after
- **THEN** the second call gives `known:accepted`, and the windows and the counts are as before

#### Scenario: A job wrong flag of an accepted entry
- **WHEN** a test accepts a workstation entry and sends a job proposal of the op `wrong` with the identifier of that entry and its body, in a run whose windows are free, and records every command of the client
- **THEN** the answer is `pending`, the pending job hash holds the flag, and no command of the call names a key under `roadmap:v1:brain-entries`

#### Scenario: The same note after its tombstone
- **WHEN** a client sends the tombstone of its entry and then the same text again, before the accept step and after it
- **THEN** each call gives `pending`, and the accept step writes an active entry that is private and waits for its review

### Requirement: A job proposal names a topic key and adds its run to a variant of the topic
A job proposal SHALL name a topic key from the closed set `check:<id>`, `test:<node id>`, `tool:<purl>`, `path:<repository path>` or `items:<sorted item numbers>`. A job proposal for a topic that a pending proposal of the same op holds SHALL add its run uid to the variant with the same rev, or SHALL add a new variant, and a topic SHALL hold at most 3 variants.

#### Scenario: Fourth variant
- **WHEN** a test sends 4 job proposals with 4 different bodies for one topic from 4 runs
- **THEN** the pending record holds 3 variants, the fourth run joins an existing variant, and the pending hash holds one field for the topic

#### Scenario: A wrong flag of a pending lesson
- **WHEN** a test sends a job lesson and then a job `wrong` flag with the same identifier and another text, and sends the same two proposals of another identifier in the other order
- **THEN** each of the 4 answers is `pending`, and the pending job hash holds 4 records with one variant each

### Requirement: Each origin class writes only its kinds, scopes and ops, into its own pending hash and limits prefix
Each origin class SHALL write only the kinds, scopes and ops of its row of the rights table, into its own pending hash and under its own limits prefix. A request outside its row SHALL get the refusal `rights`, and the origin class of a record SHALL come from the caller.

#### Scenario: Workstation and job origins
- **WHEN** a test sends a request as `ws-1` and as a job for each op, kind and scope of the table, and a request that claims another origin class than its caller
- **THEN** the workstation request lands in `brain-pending-ws`, the job request lands in `brain-pending-job:<scope>`, the origin class of each record is the one of the caller, and each other request gets the refusal `rights`

#### Scenario: The rows of the table
- **WHEN** a test reads the rights table of `brain_store`
- **THEN** a workstation row holds the ops `add`, `update`, `record`, `tombstone`, `stale`, `wrong` and `confirm` for the scopes of `service.repos` and the owner scope, `record`, `confirm` and `tombstone` only on its own entries, and the prefix `brain-limits:ws`; a job row holds the ops `add` and `wrong` for the kinds `insight` and `lesson` in the repository of its run, and the prefix `brain-limits:job`; and a curator row holds each op, with the hash `brain-pending-curator`

### Requirement: A failed proposal write is an error to the writer
A proposal write that the store does not take SHALL raise `BrainStoreError`, and no path of `propose` or of the writer function SHALL return `None` or a success for it.

#### Scenario: Store does not answer
- **WHEN** a test makes the Valkey fake fail the write of `propose` and the call of `write_entries`
- **THEN** each call raises `BrainStoreError` with the command name and no value

### Requirement: A url link of a job entry is stored unchecked, and other url links get a HEAD to an allowed host
A `url:` link of a job entry SHALL get `checked: false` and no request. A `url:` link of another origin to a host of `roadmap.brain.url_hosts` SHALL get one `HEAD` through `devops_cli.http.entry` at the level `public` with no redirect to another host, and a link to another host SHALL get no request. A link that cannot be read and a request that fails SHALL give `checked: false`, and the check SHALL go on with the next link. A read SHALL stop after 10 seconds.

#### Scenario: Link checks
- **WHEN** a test checks a job link and a workstation link on a fake HTTP edge, and a link whose host answers with a redirect to another host
- **THEN** the job link has `checked: false` and no request, the workstation link gets one `HEAD` to the allowed host and `checked: true`, and the redirect is refused with `checked: false`

#### Scenario: Links that cannot be checked
- **WHEN** a test checks a link with a host in brackets that is no address, a link with a port that is no number, a redirect to an address that cannot be read, a host that refuses the connection, a host that is silent, a private address, a link with a control character and then a good link
- **THEN** only the last link has `checked: true`, and the log has the type of each failure and no address

#### Scenario: One accept run decides the proposals after a bad link
- **WHEN** the pending hash holds three proposals and the source of one is `url:https://[your-host`
- **THEN** one run of the accept step decides all three, and the entry of that proposal holds its link with `checked: false`

### Requirement: A job proposal reads only the keys that the user sweep holds
A proposal with origin `job` SHALL send a command only on a key that a `~` or `%R~` selector of the `sweep` line of `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` matches: `roadmap:v1:brain-pending-job*`, `roadmap:v1:brain-deny*`, `roadmap:v1:brain-jobdigest*` and `roadmap:v1:brain-limits:job:*`. It SHALL read no key of `roadmap:v1:brain-entries*` and no pending hash of another origin class, and the template SHALL keep `sweep` without a selector on those keys.

#### Scenario: Job proposal key reads
- **WHEN** a test runs `propose` with origin `job` for one lesson, one `wrong` flag and one proposal of a repository that `service.repos` does not list, on the in-memory Valkey of `tests/support/fakes/valkey.py`, and records each command that the client, its pipelines and its windows of `limits` send
- **THEN** each argument of each command that starts with `roadmap:` matches a `~` or `%R~` selector of the `sweep` line of `ROADMAP_STATE_VALKEY_ACL_TEMPLATE`, and no argument starts with `roadmap:v1:brain-entries`

### Requirement: The wrong flags of a job run have their own cap of 5
`roadmap.brain.job_wrong_per_run` SHALL be a hard setting `roadmap.brain.*` with the default 5 and the ceiling 5. A `wrong` flag of origin `job` SHALL charge a moving window of its own run under `roadmap:v1:brain-limits:job:` with that cap, apart from the `roadmap.brain.job_per_run` window of the lesson of the run, and it SHALL charge the repository day window `roadmap.brain.job_per_day`. The lesson of the run SHALL charge the `roadmap.brain.job_per_run` window and the repository day window.

#### Scenario: Five wrong flags and one lesson
- **WHEN** a test submits 1 job lesson proposal and 5 job `wrong` flags in one run of one repository under the default settings
- **THEN** the 6 results are `pending`, and a 6th `wrong` flag of that run gives `refused_cap` with the rule `rate`

#### Scenario: Wrong flags before the lesson
- **WHEN** a test submits 5 job `wrong` flags and then 1 job lesson proposal in one run of one repository under the default settings
- **THEN** each of the 6 results is `pending`

#### Scenario: A cap lower than 5
- **WHEN** a test sets `DEVOPS_CLI_ROADMAP_BRAIN_JOB_WRONG_PER_RUN` to 2 and submits 3 job `wrong` flags in one run
- **THEN** the third flag gives `refused_cap` with the rule `rate`, and a lesson proposal of that run is still `pending`

### Requirement: A tombstone takes back the pending texts of the note at once
When a workstation sends `tombstone`, `propose` SHALL delete each pending `add` and `update` proposal of that client for the identifier, in each mode. With no entry left to end, it SHALL answer `known:withdrawn`. For an entry of the client it SHALL write one pending tombstone. It SHALL refuse with the rule `rights` when the client has no entry and no pending proposal of that identifier.

#### Scenario: A note that still waits
- **WHEN** a client sends a note, sends its tombstone, and the accept step runs
- **THEN** the tombstone answers `known:withdrawn`, the pending hash is empty after it, and the store holds no entry

#### Scenario: The note of another client
- **WHEN** a second client sends the tombstone of an entry, or of a pending note, of the first one
- **THEN** each answer is the refusal `rights`, and the entry and the pending note stay as they were

### Requirement: The accept step ends the entry of a deleted note before any other proposal
In mode `on` the accept step SHALL decide each tombstone of a scope before its other proposals. The writer SHALL set the state `retired`, the visibility `private`, `invalid_at` and `ended_by` `tombstone`, for each kind and state, and SHALL record the deny `tombstone` in the same transaction. It SHALL refuse a tombstone of a client that did not write the entry. A curator proposal that waits for that entry SHALL be refused.

#### Scenario: A public entry
- **WHEN** a test sends the tombstone of a public entry and runs the accept step
- **THEN** search, show, list and the start digest of its client in a public repository hold no text of it, and the rules for a job digest and for public output refuse it

#### Scenario: A full scope
- **WHEN** the scope is at its entry cap, an older note waits, and a tombstone follows
- **THEN** the accept step applies the tombstone first and refuses the note after it

#### Scenario: A verdict that waits
- **WHEN** a curator `publish`, `restore` or `update` waits for the entry
- **THEN** the accept step ends the entry and refuses the curator proposal

### Requirement: A damaged pending record stops no other proposal
The accept step SHALL read a pending record only when each field has the form that `propose` writes, its id, scope and origin class name its place, and its author is its client. An id, a rev, a mark and a name in `provenance` have a closed form. A damaged record SHALL get no decision in the modes `on` and `plan` and count as none. Each run SHALL write one `brain_left_out` log line with its id, origin, scope and damaged field, and no text of it, but none for a newer schema.

#### Scenario: A damaged record between two good ones
- **WHEN** the pending hash holds a record with `sources` of `null`, of `7` or of `[7]` between two good ones, and a plan run and an accept run read it
- **THEN** each run decides both good ones and raises nothing, the counter counts two accepted proposals, the damaged field is as before, and the log holds one line for each run that names `sources`

#### Scenario: The other fields of a record
- **WHEN** a record between two good ones has another field with no right form, names the id, the scope or the origin of another one, or is no JSON object
- **THEN** each run decides the two good ones only, and the log names the field and holds no text of the record

#### Scenario: A verdict that names a decision
- **WHEN** a waiting `retire` of the curator gets the kind `decision`, which `propose` refuses, and another proposal waits after it
- **THEN** the accept step refuses the verdict with the rule `decision`, leaves the entry as it is and decides the other proposal

### Requirement: Mode plan names the tombstones that it would apply
In mode `plan` the proposals step SHALL write one `brain_plan` log line with the ids and the verdict of each pending tombstone, and SHALL change no entry and no deny. The line SHALL reach the stderr of the command and SHALL hold no text of the entry.

#### Scenario: A plan run
- **WHEN** a test runs `devops roadmap brain daily --all-scopes` in mode `plan` with one pending tombstone
- **THEN** the stderr holds one `brain_plan` line with the identifier, and the entry is as before

### Requirement: A note keeps its entry under its name, harness and repository
The identifier of a note SHALL be the hash of the client, the harness, the repository of the note and its origin key. The rev of a note SHALL cover its title, its kind, its security class and its body. A repository that `service.repos` does not hold SHALL get the refusal `rights`.

#### Scenario: A new title
- **WHEN** a test sends two notes with one origin key, one body and two titles, and accepts them
- **THEN** the store holds one entry with the later title

#### Scenario: One name in two places
- **WHEN** a test sends one origin key from two harnesses, and from two repositories to the owner scope
- **THEN** each pair gives two entries

### Requirement: A write to the owner scope and a note of an adapter arrive as private
The store SHALL set `gate_private` for each workstation proposal to the owner scope and for each note that names an adapter, also when the caller does not send `private_source`. Each other write SHALL keep its rule.

#### Scenario: Public session and public text
- **WHEN** a session of a public repository sends one public text to the owner scope, as a memory note, and with no option of a note
- **THEN** the first two pending records hold `gate_private` true, and the third holds false

### Requirement: A caller sets the security class and never clears it
A note with the security class SHALL get the mark `security` and `gate_private` true, as a text with a word of that class does. The entry SHALL keep the class, the mark and `gate_private` when a later proposal does not name the class.

#### Scenario: A later text with no class
- **WHEN** a test accepts a note with the class and then accepts a new body for it, as a note with no class and as `brain update`
- **THEN** the entry holds the new body, the mark `security` and `gate_private` true

### Requirement: A proposal with a source that cannot be read is refused
`propose` SHALL refuse a proposal with the rule `source` when the URL parser refuses one of its `url:`, `http` or `https` sources, and SHALL write nothing. The rule SHALL NOT be `schema`, because a client keeps a record that got `refused:schema` and sends it again.

#### Scenario: Sources with a wrong host or port
- **WHEN** a test sends a proposal with the sources `gh:acme/widgets#7` and `url:https://[your-host`, one with `https://[your-host` and one with `https://docs.example.com:port/x`
- **THEN** each answer is the refusal `source`, and no pending hash holds a record

### Requirement: A record of a topic says which texts it holds
Each later variant of a topic SHALL hold the title of its run. A run whose text has no place, because 3 variants are there, SHALL be in `unread` of the variant that it joins. The write of a run SHALL read the record again in its transaction, so that it loses no text of another run. When the record is gone at that moment, the text SHALL be a new proposal.

#### Scenario: A run whose text has no place
- **WHEN** 4 runs send 4 bodies for one topic
- **THEN** the first variant names the fourth run in `runs` and in `unread`

#### Scenario: Two runs write at the same time
- **WHEN** another run joins the topic between the scan and the write of a run
- **THEN** the record holds the texts of both runs

#### Scenario: The review takes the record away
- **WHEN** the field goes between the scan and the write of a run
- **THEN** the answer is `pending`, and a new field holds the text of the run for 7 days

### Requirement: A damaged pending record ends as a proposal does
A run of the accept step in mode `on` SHALL give the pending field of each damaged record an end after 45 days, unless the field ends before that. A run in mode `plan` SHALL change no field, and no run SHALL change the value of a damaged record. The field of a newer schema SHALL keep its end.

#### Scenario: Fields with no end, an earlier one and a later one
- **WHEN** three damaged fields have no end, an end in 1 hour and one in 10 years, beside a record of a newer schema with no end, and a plan run and then an accept run read them
- **THEN** the plan run changes no end, and the accept run leaves ends of 45 days, 1 hour and 45 days and none for the newer schema

### Requirement: The accept step repeats the checks of propose
`propose` and the accept step SHALL check the caller, the limits, the identifier, the rights and the gate of a proposal with one function. A waiting record of each op that breaks one SHALL get the rule that `propose` gives, in the modes `on` and `plan`. Mode `on` SHALL delete its pending field and count it as `refused_gate`. A mark that the gate finds SHALL go to the entry, and each mark of the record SHALL stay. No log line SHALL hold a text of the record.

#### Scenario: Limits
- **WHEN** a waiting record gets an unknown kind, a title of 201 characters, 21 sources or an identifier that starts with `_`, and a plan run and an accept run read it
- **THEN** both runs refuse it with the rule that `propose` gives for the same request, the store holds no entry, and the pending field is gone

#### Scenario: An op that the step does not decide
- **WHEN** a waiting record of a workstation gets the op `zz` or `publish`, or a `wrong` gets a title of 201 characters, beside a good `wrong`
- **THEN** both runs refuse the changed record with the rule `rights`, `rights` or `schema`, and the good one waits

#### Scenario: A text that no gate read
- **WHEN** a waiting record holds a text of the form of a secret in `provenance`, `marks`, `topic` or `variants`, and a good record waits beside it
- **THEN** the good record gets its entry, and no entry and no log line holds the text

#### Scenario: A mark that the record leaves out
- **WHEN** the body of a waiting record holds an injection text and its `marks` are empty
- **THEN** the entry holds the mark `injection`

#### Scenario: A record of an older release
- **WHEN** a record that the first release of the pending hashes wrote waits, with a web address that cannot be read among its sources
- **THEN** the accept step writes its entry, with `checked` false for that link

### Requirement: A request names an entry by its id
`propose` SHALL refuse a request with the rule `identifier` when its identifier is not 16 lowercase hex characters, with or without `entry:` before them, and SHALL write nothing. The rule SHALL NOT be `schema`, because a client keeps a record that got `refused:schema` and sends it again. A request that is no job proposal and names a topic key SHALL get the rule `schema`.

#### Scenario: A text in the place of an id
- **WHEN** a test sends an `update`, a `wrong` and a `tombstone` whose identifier is a text
- **THEN** each answer is `refused:identifier`, no pending hash holds a record, and no log line holds the text

### Requirement: A request holds only text that an output can encode
`propose` SHALL refuse a request with the rule `text` when its title, body, topic, origin key, a source or a name of a verdict holds half of a surrogate pair, and SHALL write nothing and raise nothing. The rule SHALL NOT be `schema`. A whole pair is one character and SHALL pass.

#### Scenario: Half of a pair
- **WHEN** a test sends a proposal with half of a surrogate pair in one of its texts, and one with an emoji in each text
- **THEN** the first answer is `refused:text` and leaves no pending field, and the second proposal waits

### Requirement: The accept step makes the rev of a waiting record again
The accept step SHALL write the rev that `propose` makes from the text of the waiting record, and not the rev that the record claims. A deny of `capacity` SHALL hold it too. When the entry in the scope of an `add` or `update` holds this rev, the step SHALL leave the entry as it is and refuse the proposal, in the modes `on` and `plan`. The text of a deleted note SHALL count as new.

#### Scenario: A new body under the judged rev
- **WHEN** a waiting `update` has a new body and the rev of the entry, beside a waiting `publish` on this rev, and the accept step runs
- **THEN** the verdict applies to the judged text first, and the entry then holds the new body and its rev, is private and waits for a review

#### Scenario: The judged body with a new title
- **WHEN** the same record holds the body of the entry and a new title
- **THEN** the entry keeps its title and its links, and the verdict makes it public

#### Scenario: A note of release 0.444.0
- **WHEN** a note that release 0.444.0 wrote waits, the accept step runs, and its client sends the same note again
- **THEN** the store holds its entry, and the answer is `known`

### Requirement: A run decides each verdict before it writes a text
The accept step SHALL decide the waiting proposals of a scope in this order: the tombstones, the verdicts of the curator, then the texts and the records. Each group SHALL start with the oldest one. So a verdict SHALL apply only to an entry from before the texts of its run, also when a failure ends a run early.

#### Scenario: The judged body comes back with a new title
- **WHEN** a first waiting record puts another text into the entry, ends it or takes it into another scope, and a second one has the judged body and a new title, beside a waiting `publish`
- **THEN** the entry with the new title is private and waits for a review, and no verdict waits

#### Scenario: A run that ends early
- **WHEN** the store fails after the same run wrote the new title, and the next run ends
- **THEN** the entry with the new title is private and waits for a review

#### Scenario: A new text for the second entry of a pair
- **WHEN** a waiting `supersede` names a second entry, and a waiting record has a new text for it
- **THEN** the first entry is superseded, and the second one then gets the new text

### Requirement: One source has at most 2,048 characters
`propose` and the accept step SHALL refuse a proposal with a longer source with the rule `schema`, and SHALL write no entry. The push of memory notes SHALL leave out a longer link of a note.

#### Scenario: A source above the limit
- **WHEN** a test sends a source of 2,049 characters to `propose`, writes the same record into the pending hash, and runs the accept step
- **THEN** both give the refusal `schema`, and the store holds no entry
