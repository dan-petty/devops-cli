# roadmap-job-comments Specification

## Purpose
A roadmap job posts a comment on an item only when the facts change, so a round that finds the same facts, or a rerun after a stop of the Service, does not repeat the comment.

## Requirements

### Requirement: A job posts no comment that repeats its own recent comment
A store SHALL refuse a comment that holds a job marker when a comment with the same text, with commits, digests and run IDs left out, is in the trailing run of comments with that marker on the item and is less than 7 days old. It SHALL count the refusal in `devops_cli_roadmap_comment_repeats_refused_total` by the row of the job.

#### Scenario: The same wait at a new commit
- **WHEN** refine posts a wait comment and the next round posts the same text at another commit
- **THEN** the item holds one comment and the counter adds 1 under the row `refine`

#### Scenario: A changed fact
- **WHEN** the second comment names another blocker
- **THEN** both comments post

#### Scenario: A person's reply
- **WHEN** a person replies between the two comments
- **THEN** both comments post

#### Scenario: A stop after each write
- **WHEN** the stage job returns an item to New and the Service stops after its comment or after its Status write
- **THEN** the next round posts no second comment

### Requirement: A refused refine repeat starts the wait at its round
When the store refuses a comment of refine as a repeat, refine records the round read time in `refine.read_at`. The wait of the item SHALL start at `refine.read_at`, so a change of a cited path or a named issue before the round SHALL NOT end the wait again.

#### Scenario: One change of a cited path
- **WHEN** a commit changes the cited path of a waiting item, the new look finds the same wait, and two more rounds run
- **THEN** the item holds one refine comment, and the change gave one model call

#### Scenario: A second change
- **WHEN** a second commit changes the cited path after that round
- **THEN** the rounds after it make one more model call

### Requirement: Shared marked-comment writer
The roadmap SHALL provide one marked-comment writer in `steps/comment.py` with `post(target, marker, key, body)`. It SHALL edit an existing marked comment only when the comment author login equals the GitHub session login.

#### Scenario: Writer updates an existing marked comment
- **WHEN** A target already holds a comment with the marker and key whose author login equals the GitHub session login.
- **THEN** The writer edits that comment and adds no second comment.

#### Scenario: Marked comment of another author is not edited
- **WHEN** A target holds a comment with the marker and key whose author login does not match the GitHub session login.
- **THEN** The writer creates a new comment and does not edit the other author's comment.

#### Scenario: Marked comment with no author login is not edited
- **WHEN** A marked comment has no author login.
- **THEN** The writer creates a new comment and leaves the comment unchanged.

### Requirement: Marker read before post
The writer SHALL read the target's marked comments before it writes a comment.

#### Scenario: Read precedes write
- **WHEN** The writer posts a marked comment to a target.
- **THEN** The target records a comment list before the create or update call.

### Requirement: Repeat guard refuses a repeat
The writer MUST rely on the #4793 store guard to refuse a repeated marked comment.

#### Scenario: Second run posts nothing
- **WHEN** The same marker, key and body already exist on the target.
- **THEN** The writer makes no comment write, and the store guard refuses the repeat.

### Requirement: All comment sites use one writer
Every roadmap module that posts a marked comment SHALL call `steps/comment.py`, and no other module SHALL call `comment_on_issue` or `comment_on_pull`.

#### Scenario: Structural test rejects a direct caller
- **WHEN** A module outside `steps/comment.py` calls `comment_on_issue` or `comment_on_pull`.
- **THEN** The structural test fails.

### Requirement: Stop replay leaves no extra comments
The stage, refine and implement jobs SHALL pass the stop-after-each-write harness with no extra comments.

#### Scenario: A stop after each write leaves no extra comment
- **WHEN** `stop_after_each_write` runs each job.
- **THEN** `StopReplay.extra_comments()` is empty for every stop.

### Requirement: The repeat guard keeps the question of a frame
The fingerprint of a comment SHALL hold the hash of the owner question that a frame in the comment asks, so two frames that differ only in that hash SHALL both post, and the same frame again SHALL be a repeat.

#### Scenario: Two frames that name the place of two questions
- **WHEN** refine posts the frame of one question and then the frame of another question, each with the same place text, and then the second frame again
- **THEN** the item holds the two frames, and the third comment is refused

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

### Requirement: The client comment gives its page as its url
The client `IssueComment` of `devops_cli.github.client` SHALL keep the GitHub `html_url` of a comment in its field `html_url` and SHALL give it as `url`. It SHALL NOT keep the API address that GitHub sends as `url`. A comment with no `html_url` SHALL give `url` None.

#### Scenario: A comment listing with the API address and the page
- **WHEN** the test `test_each_comment_of_an_issue_gives_its_page_as_its_url` reads two comments through `GitHubClient.list_issue_comments`, and each comment holds its API address as `url` and its page as `html_url`
- **THEN** each `IssueComment` holds the page of its comment in `html_url` and in `url`

#### Scenario: A comment with no page
- **WHEN** the test `test_an_issue_comment_with_no_page_gives_no_url` builds a client `IssueComment` from an id, a body and an author, as `Target.create_comment` does, and validates a payload with `url` and no `html_url`
- **THEN** validation passes, and both records hold None in `html_url` and in `url`

### Requirement: The writer gives the page of the matched client comment
`write_job_comment` SHALL read the page of a matched comment as `url` on the store `IssueComment` and on the client `IssueComment`, with no fallback. When a matched comment stops the write, the writer SHALL give the page of that comment to `make_result`.

#### Scenario: Each write that a client comment stops
- **WHEN** the test `test_a_write_over_a_client_comment_gives_the_page_of_the_matched_comment` calls `write_job_comment` over one client comment that GitHub lists with its page, in 4 cases
- **AND** the 2 STATE cases are an equal comment and a repeat of the text of another login
- **AND** the 2 EVENT cases are an event with the same facts and an event with other facts and the same text
- **THEN** each call writes no comment and gives `make_result` the page of the client comment and False
