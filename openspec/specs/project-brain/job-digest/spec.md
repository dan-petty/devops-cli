# project-brain/job-digest Specification

## Purpose

The job digest of the project brain (#11724): the key `roadmap:v1:brain-jobdigest:<owner>/<name>` that the repair step of `brain-daily` writes for each repository, so that a stage job or an implement job can read approved brain entries with one `GET` and no right on the entries hash. The capability holds the entries that get in, their order and form, the limits, and what a purge does with the key. It also holds what a run does with the digest (#9695): the entries that it takes, their rank and cap, the holdout, the file for the lesson and the `wrong` flags of the agent, the send of `publish`, and the fields of the result line.

## Requirements

### Requirement: The repair step writes the job digest of its repository
In each mode except `off`, `run_repair` SHALL write `roadmap:v1:brain-jobdigest:<owner>/<name>` with a time to live of 3 days. The JSON object SHALL hold `schema`, `repo`, `at` and the list `entries`. A digest with no entry SHALL replace an older one. A store that does not answer SHALL raise `BrainStoreError`.

#### Scenario: The digest of a plan run
- **WHEN** repair runs in mode `plan` or `on` and the store holds one approved public entry of the repository
- **THEN** the key holds that entry with the time of the run, and its time to live is 259,200 seconds

#### Scenario: Mode off
- **WHEN** repair runs in mode `off`
- **THEN** the store holds no digest

#### Scenario: The entry left the store
- **WHEN** the next run finds no entry
- **THEN** the digest has an empty list and a new time to live

### Requirement: A job digest holds only entries that a job may read
The writer SHALL pick entries of the scope of the repository and of the owner scope that `allowed_visibility` admits for `Purpose.JOB_DIGEST`. It SHALL ask for the visibility of the repository only when an approved private entry depends on it, and SHALL count each answer but `private` as public.

#### Scenario: A public repository, or one with no answer
- **WHEN** the scopes hold approved public and approved private entries, and GitHub says public or gives no answer
- **THEN** the digest holds the public entries only

#### Scenario: A private repository
- **WHEN** GitHub says private
- **THEN** the digest also holds the approved entries of job and curator origin of its own scope, and no private entry of a workstation or of the owner scope

#### Scenario: No private entry
- **WHEN** no approved private entry waits in the scope of the repository
- **THEN** the writer sends no GitHub request

### Requirement: An entry that is not settled stays out of a job digest
The writer SHALL leave out an entry that is not active or that has a newer schema, both entries of a conflict while both are active, and an entry whose client deleted its note, also while the tombstone waits.

#### Scenario: An open conflict
- **WHEN** two active entries are in conflict, by the label `conflict_with` of one or of both
- **THEN** the digest holds neither

#### Scenario: A conflict that ended
- **WHEN** the other entry of a conflict is superseded or left the store
- **THEN** the digest holds the entry that is active

#### Scenario: A tombstone that waits
- **WHEN** the client of a published note deleted it and the accept step did not run
- **THEN** the digest does not hold the entry, and it still holds an entry that another client wrote and one whose new text waits

### Requirement: A job digest has a fixed order, form and size
The digest SHALL order its entries by the kind order of the start digest and then the newest first. Each entry SHALL hold `identifier`, `scope`, `kind`, `title`, `body`, `updated_at` and `visibility` only. The digest SHALL hold at most 200 entries and 65,536 bytes. An entry that does not fit SHALL give its place to the next one that does. The log line `brain_jobdigest` SHALL count the entries in it and those that the limits leave out.

#### Scenario: Too many entries
- **WHEN** a job may read 205 entries
- **THEN** the digest holds the first 200 of the order, and the log line counts 5 as left out

#### Scenario: Too many bytes
- **WHEN** the fifth large entry goes above the limit and a small one follows
- **THEN** the digest holds four large entries and the small one, and has at most 65,536 bytes

### Requirement: A purge keeps the end of a job digest
The purge of an entry SHALL take the entry out of each job digest and SHALL keep the time to live of the key. It SHALL write no digest whose key ended after the read.

#### Scenario: A digest with a time to live
- **WHEN** a purge rewrites a digest that ends in 500 seconds
- **THEN** the digest holds the other entries and still ends in at most 500 seconds

#### Scenario: A digest that ends during the purge
- **WHEN** the key ends between the read and the write
- **THEN** the store holds no digest, and the purge does not count it as rewritten

### Requirement: A run takes only the entries that are for its repository
`prepare` of a stage run and of an implement run SHALL read the job digest of its repository with one `GET`. It SHALL take only an entry of the scope of the repository or of the owner scope with the visibility `public`. When GitHub reports the repository as private, it SHALL also take an entry of its own scope that is not public. It SHALL take no entry with another form and none of a digest that names another repository.

#### Scenario: A wrong digest of a public repository
- **WHEN** the digest of a public repository also holds a private entry, an entry with no visibility or an entry of another repository
- **THEN** no text of this entry is in the digest file, and its id is not in the state file, the result line or the record of the item

#### Scenario: A private repository
- **WHEN** GitHub reports the repository as private, and the digest holds a private entry of its scope and one of the owner scope
- **THEN** the run gets the entry of its own scope only

### Requirement: The digest of a run is ranked and capped
`prepare` SHALL order the entries by the kind order and, in one kind, by the BM25 score against the title and the body of the item. It SHALL write whole entries of at most `roadmap.brain.job_digest_max_tokens` tokens (default 2,000) to `work/brain-digest.md`, and the ids of these entries to the state file. It SHALL write each entry as JSON on one line in a fenced block under `entry:<id>`.

#### Scenario: More text than the cap
- **WHEN** the entries hold more than 2,000 tokens and a small one is the last
- **THEN** the file holds at most 2,000 tokens, each entry in it is whole, and the small one is in it

#### Scenario: A body with a fence and markup
- **WHEN** a body holds a line of backticks, a heading and `<!`
- **THEN** the file has one block for the entry, and the whole body is in it

### Requirement: A store with no digest stops no run
A key that is missing, a store that fails, a digest that `prepare` cannot read and a store with no answer in `roadmap.brain.job_prepare_seconds` (default 5) SHALL each give an empty digest, and the run SHALL go on.

#### Scenario: A store that hangs
- **WHEN** the store does not answer
- **THEN** `prepare` goes on at the limit with an empty digest and logs the reason

### Requirement: A share of the runs is a holdout with no digest
A hash of the run name with the salt `brain-holdout` SHALL put `roadmap.brain.job_holdout_percent` percent of the runs (default 10) in the holdout. Such a run SHALL get no digest file, the arm `holdout` and an empty list of ids. The run name SHALL be the name of the Workflow, with the attempt for a stage run. `publish` SHALL read the arm that `prepare` wrote. A run with no Workflow SHALL always get a digest.

#### Scenario: A run in the holdout
- **WHEN** the hash of the run name is under the share
- **THEN** the run has no `work/brain-digest.md`, and the result line holds `brain_arm=holdout` and `brain_exposed=[]`

### Requirement: The task asks for a lesson in a file that git ignores
`prepare` SHALL add `.brain/` to `.git/info/exclude` of the clone. The task of the stage agent and of the implement agent SHALL name the digest file as data, SHALL ask for at most one lesson in `.brain/proposals.jsonl` and for a `wrong` flag only on an entry of the digest, and SHALL forbid an entry id in a commit.

#### Scenario: A file of the agent
- **WHEN** the agent writes `.brain/proposals.jsonl` and runs `git add -A`
- **THEN** `git status --short` lists no path of `.brain/`

#### Scenario: A run with no entry
- **WHEN** the run is in the holdout or its digest is empty
- **THEN** the task asks for a lesson and names no digest file and no flag

### Requirement: The agent phase hands over a valid proposals file
After the agent of each engine ends, the phase SHALL move a valid `.brain/proposals.jsonl` to `out/brain-proposals.jsonl` and SHALL delete `.brain/`. A valid file holds one JSON object on each line, at most 4,096 bytes, at most 1 lesson and 5 flags, a topic key of the closed set for the lesson, and flags for entries of the digest of the run only. The phase SHALL drop each other file, SHALL count it, and SHALL follow no link.

#### Scenario: A file at the limits
- **WHEN** a Coder run or a Kilo run leaves one lesson and five flags
- **THEN** `out/` holds the file and the clone holds no `.brain/`

#### Scenario: A file that is not valid
- **WHEN** the file holds a second lesson, a topic outside the set, a flag for another entry, a line that is no JSON object or 4,097 bytes
- **THEN** `out/` holds no proposals file, and the result line holds `brain_dropped=1`

### Requirement: Publish sends the proposals as a job and fails no run
`publish` SHALL check the file again and SHALL send the lesson and the flags through `propose` with the origin `job`, the engine as the client and the run name. It SHALL stop after `roadmap.brain.job_publish_seconds` (default 10) and send no other proposal. No answer and no error of the store SHALL change the result of the run. Each proposal with no answer SHALL count in `devops_cli_brain_proposals_total` with the outcome `unsent`.

#### Scenario: A store that fails
- **WHEN** the store takes no proposal of a run with one lesson
- **THEN** the run ends as before, the result line holds `brain_unsent=1`, and the counter counts 1

#### Scenario: A lesson that the gate refuses
- **WHEN** a lesson holds a secret
- **THEN** the store holds no proposal, no log line holds the secret, and `brain_unsent` is 0

### Requirement: The result line names the arm and the entries of a run
The result line of a stage run and of an implement run whose `publish` ran SHALL hold `brain_arm`, `brain_exposed_count`, `brain_wrong_flags`, `brain_unsent`, `brain_dropped` and `brain_exposed`, the ids as one JSON list. `publish` SHALL add the ids to `devops_cli_brain_job_exposed_total` and the flags to `devops_cli_brain_job_wrong_flags_total`, each with the label `row`.

#### Scenario: Two entries and one flag
- **WHEN** the digest gave two entries and the agent flagged one
- **THEN** the line holds `brain_arm=digest`, `brain_exposed_count=2`, `brain_wrong_flags=1` and the two ids, and the counters count 2 and 1
