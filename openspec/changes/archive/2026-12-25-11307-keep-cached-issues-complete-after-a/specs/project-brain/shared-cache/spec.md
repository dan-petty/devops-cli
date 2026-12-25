## RENAMED Requirements

- FROM: `### Requirement: A delivery that says that an issue left removes its entry`
- TO: `### Requirement: A delivery that carries an issue removes its cached entry`

## REMOVED Requirements

### Requirement: Webhook issue caching decodes job records
**Reason**: A webhook delivery builds no cached issue record now, so no delivery decodes the job
record of a payload body. The store decodes the job record of each issue that it reads from GitHub
with `decode_job_record`, and `tests/roadmap/implement/test_roadmap_implement_records.py` holds the
tests of that decode.
**Migration**: None. The payload body of a delivery reaches no cache entry: the delivery removes the
entry, and the next read of the issue reads GitHub.

## MODIFIED Requirements

### Requirement: A delivery that carries an issue removes its cached entry
For each delivery that it takes, and each own write of the App bot, whose payload carries an
issue with a number, the roadmap consumer of the webhook route SHALL remove that brain entry
before it creates the intake unit or the sweep of the delivery, and SHALL write no entry from the
payload. It SHALL send no GitHub request for the delivery.

#### Scenario: A newer delivery over a complete entry
- **WHEN** the `valkey_server` fake holds a complete entry of issue 42 of a public repository, with
  3 comments, a milestone, a parent, a sub-issue count, an author login and an author association,
  and a signed delivery `issues` with the action `labeled` comes for issue 42 with a newer
  `updated_at`
- **THEN** `cached_issue` returns None for issue 42, no record of the fake holds 0 comments, no
  milestone, no parent or no author, and the fake GitHub client records no request

#### Scenario: A transferred issue and a deleted issue
- **WHEN** the `valkey_server` fake holds an entry of issue 42 of a public repository, and a signed
  delivery `issues` with the action `transferred`, or with the action `deleted`, comes for issue 42
- **THEN** the route answers 202, and the shared tier holds no entry of issue 42 when the Service
  creates the sweep and after

#### Scenario: A delivery of the App itself
- **WHEN** a signed delivery whose sender is the bot of the App comes for issue 42, one time while
  the shared tier holds no entry of issue 42 and one time while it holds one, and each of the
  events `issues` and `issue_comment`
- **THEN** the route answers 200 each time, the shared tier holds no entry of issue 42 after each
  delivery, and no Workflow exists

#### Scenario: A comment delivery of a person
- **WHEN** the `valkey_server` fake holds an entry of issue 42 of a public repository, and a signed
  delivery `issue_comment` whose sender is a person with write access comes for issue 42
- **THEN** the fake holds no entry of issue 42 after the delivery

#### Scenario: A delivery with no issue number
- **WHEN** a signed delivery `pull_request` whose payload holds no issue, and a signed delivery
  whose payload carries no `issue` field, come for a public repository whose entry the fake holds
- **THEN** the fake keeps the entry

### Requirement: The brain holds the issue that a row reads
The project brain SHALL hold one entry for each issue that a roadmap row reads in a Service
repository that the shared tier takes from the process (a public repository, and a private
repository under the `sweep` ACL user), with the title, body, labels, state, update time and job
record of that issue.

#### Scenario: A stored issue comes back
- **WHEN** A store writes the entry of an issue of a public repository.
- **THEN** The brain gives the title, body, labels, state, update time and job record of that
  issue, and the fake GitHub client receives no request.
