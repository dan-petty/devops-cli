## MODIFIED Requirements

### Requirement: A known rev in any state answers known and counts against no cap
A workstation or curator proposal whose scope, identifier and rev are held as a pending proposal, an active, stale, retired or superseded entry SHALL get the answer `known:<state>` and SHALL charge no rate, count or byte cap. A job proposal SHALL get `known:pending` from `roadmap:v1:brain-pending-job*` only and SHALL read no key of `roadmap:v1:brain-entries*`.

#### Scenario: Known rev after accept
- **WHEN** a test sends a proposal, accepts it, and sends the same text again with the windows of `limits` and the counts of the hashes recorded before and after
- **THEN** the second call gives `known:accepted`, and the windows and the counts are as before

#### Scenario: A job wrong flag of an accepted entry
- **WHEN** a test accepts a workstation entry and sends a job proposal of the op `wrong` with the identifier of that entry and its body, in a run whose windows are free, and records every command of the client
- **THEN** the answer is `pending`, the pending job hash holds the flag, and no command of the call names a key under `roadmap:v1:brain-entries`

### Requirement: A job proposal names a topic key and adds its run to a variant of the topic
A job proposal SHALL name a topic key from the closed set `check:<id>`, `test:<node id>`, `tool:<purl>`, `path:<repository path>` or `items:<sorted item numbers>`. A job proposal for a topic that a pending proposal of the same op holds SHALL add its run uid to the variant with the same rev, or SHALL add a new variant, and a topic SHALL hold at most 3 variants.

#### Scenario: Fourth variant
- **WHEN** a test sends 4 job proposals with 4 different bodies for one topic from 4 runs
- **THEN** the pending record holds 3 variants, the fourth run joins an existing variant, and the pending hash holds one field for the topic

#### Scenario: A wrong flag of a pending lesson
- **WHEN** a test sends a job lesson and then a job `wrong` flag with the same identifier and another text, and sends the same two proposals of another identifier in the other order
- **THEN** each of the 4 answers is `pending`, and the pending job hash holds 4 records with one variant each

## ADDED Requirements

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
