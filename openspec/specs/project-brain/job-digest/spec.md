# project-brain/job-digest Specification

## Purpose

The job digest of the project brain (#11724): the key `roadmap:v1:brain-jobdigest:<owner>/<name>` that the repair step of `brain-daily` writes for each repository, so that a stage job or an implement job can read approved brain entries with one `GET` and no right on the entries hash. The capability holds the entries that get in, their order and form, the limits, and what a purge does with the key.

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
The digest SHALL order its entries by the kind order of the start digest and then the newest first. Each entry SHALL hold `identifier`, `scope`, `kind`, `title`, `body` and `updated_at` only. The digest SHALL hold at most 200 entries and 65,536 bytes. An entry that does not fit SHALL give its place to the next one that does. The log line `brain_jobdigest` SHALL count the entries in it and those that the limits leave out.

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
