## ADDED Requirements

### Requirement: Single job-comment writer
`RoadmapStore` SHALL expose one `job_comment` method that writes a job comment for an issue target and for a pull request target.

#### Scenario: Issue and pull request targets use one writer
- **WHEN** a test calls `RoadmapStore.job_comment` with an issue target and with a pull request target
- **THEN** the fake store records both comments through the writer and each body ends with the hidden key line from the registry

### Requirement: STATE edits in place
A `STATE` job comment SHALL edit the one comment of its job and key in place, and SHALL create one only when none exists.

#### Scenario: Second STATE post edits the first
- **WHEN** a test posts a `STATE` job comment twice with the same job and key
- **THEN** the store holds one comment and its body is the second body

### Requirement: Jobs do not overwrite each other
A `STATE` job comment SHALL keep a comment for each job even when two jobs use the same check name.

#### Scenario: Two jobs with one check-name key keep two comments
- **WHEN** a test posts `STATE` comments for two jobs with the same check-name key
- **THEN** the store holds two comments

### Requirement: EVENT uses sorted-facts hash
An `EVENT` job comment SHALL post only when the sorted-facts SHA-256 differs from the hash in the last event of its job and key.

#### Scenario: Reordered facts post once
- **WHEN** a test posts an `EVENT` job comment with facts in one order and then with the same facts in another order
- **THEN** the store holds one event comment

### Requirement: Person comment does not reset EVENT
`EVENT` deduplication SHALL ignore comments by persons between two events of the same job and key.

#### Scenario: A person comment does not let the same event post again
- **WHEN** a test posts an `EVENT`, adds a person comment, and posts the same `EVENT` facts again
- **THEN** the store holds one event comment and one person comment

### Requirement: Implement stop keyed by Job
The implement stop and stop-clear notes SHALL use the `implement.job` record value as the job key.

#### Scenario: A retry uses the same job key
- **WHEN** a test runs a stop and then `implement: retry` with `implement.job` set
- **THEN** the writer receives the same `implement.job` key for the stop note and the stop-clear note

### Requirement: One comment-job enum
The comment-job enum SHALL be the only source of the job markers and `COMMENT_JOBS`, and SHALL list every comment job.

#### Scenario: Every named job has one marker and one repeat rule
- **WHEN** a test builds the marker list and `COMMENT_JOBS` from the enum for fix-checks, pr-conflicts, plan drift, release, implement run, and AI review
- **THEN** each named job has one marker and one repeat rule, and a release comment on a reopened item and a plan-drift comment under a person token are job comments

### Requirement: Architectural invariant
The architectural invariant SHALL fail on a direct store or client comment call outside the writer and on a roadmap marker literal outside the registry.

#### Scenario: Direct comment calls and stray markers fail
- **WHEN** the invariant runs on a fixture with a direct `store.comment` call and a `<!-- devops roadmap ... -->` literal
- **THEN** the invariant reports both violations

### Requirement: Readers use the registry
Every reader of job comments SHALL classify comments by the registry enum, so a person's comment is never a job comment.

#### Scenario: A person comment with marker-like prose is not a job comment
- **WHEN** a test gives each reader a person comment whose text contains a job marker in prose
- **THEN** each reader classifies the comment as a person's comment

### Requirement: Writer preserves text
The job-comment writer SHALL write the full body text and SHALL not truncate or drop text.

#### Scenario: Long body is preserved
- **WHEN** a test posts a job comment whose body is longer than any display truncation limit
- **THEN** the stored body preserves the complete input body
