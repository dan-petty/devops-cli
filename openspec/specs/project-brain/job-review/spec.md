# project-brain/job-review Specification

## Purpose

The review of the proposals of jobs in the daily run of the project brain (#11863): when the lessons of a topic or the flags on an entry become a case, what the model must prove, what the new entry holds, and what goes out of the store after a verdict. The classes, the slots, the limits and the log of the review are in `project-brain/review`, and the pending records in `project-brain/proposals`.

## Requirements

### Requirement: The items of the runs count, and not the runs
The review SHALL count the items whose runs sent a lesson of a topic or a flag on an entry. The attempts of an item, and its stage run and implement run, SHALL count as one. An item SHALL belong to its repository. A run with no item in its name SHALL count as itself. A run in `unread` of a variant SHALL not count. With fewer than 2 items the review SHALL make no case.

#### Scenario: The runs of one item
- **WHEN** two attempts of an item, two Workflows of one item, or its stage run and its implement run send a lesson on one topic or flag one entry
- **THEN** the review makes no call, and the store does not change

#### Scenario: One number in two repositories
- **WHEN** item 1 of one repository and item 1 of another one flag the same entry of the owner scope
- **THEN** the entry is a case

### Requirement: The lessons of a topic are one case
The class `topic` SHALL hold each topic with lessons of 2 items or more. The request SHALL hold its kind, its key, the number, title, body and count of items of each variant with a run that counts, and the files that the key or a variant names at the head commit. It SHALL name no run. A topic that names no file SHALL get no call and SHALL end with its 7 days, and the line of the run SHALL count it as `no_file`.

#### Scenario: A topic with no file
- **WHEN** two items send lessons on `check:unit-tests` that name no file, or on a path that the head commit does not hold
- **THEN** the review makes no call, the field keeps its end, and the line of the run holds `no_file` for the class `topic`

#### Scenario: A text of judged runs only
- **WHEN** a verdict took the runs of a text, a run in `unread` keeps the variant, and 2 later items send their texts
- **THEN** the next request holds the 2 later texts only

### Requirement: An add needs lessons that agree and a file that proves them
`holds` SHALL give the op `add` when the reply names variants of 2 items or more and quotes one of them and a file. With fewer items, or with a number of no variant, the reply SHALL give no verdict and the reason `runs`. `wrong` SHALL give `refuse` with the same two quotes. `different` and `unclear` SHALL give `refuse` with no quote. The log line SHALL hold the word of the reply as the reason of a refusal.

#### Scenario: A refused topic
- **WHEN** the model answers `wrong` with both quotes, `different` or `unclear`
- **THEN** the field of the topic goes, and no entry and no proposal of the curator is there

#### Scenario: A reply that proves nothing
- **WHEN** a reply names variants of one item only, or a number of no variant, or quotes a text that no variant or no file holds
- **THEN** the store does not change

### Requirement: The new entry copies one lesson and names the runs that agree
Code SHALL copy the title and the body of the variant with the quoted words, of several the one of the most runs, into one `add` of the curator. The links SHALL be a `path:` link of each file in the request and a `run:` link of each run that agrees, 20 at most. The entry SHALL be private and SHALL wait for its approval. Another text of the topic SHALL be another entry.

#### Scenario: Two runs agree
- **WHEN** two items send two texts of one lesson, and the model gives `holds` with words of the second
- **THEN** one entry holds the title and the body of the second text, the file and the names of both runs, and the next run judges its approval

#### Scenario: Two items send one text
- **WHEN** two items send the same text, also in two records of one topic
- **THEN** the request holds one variant with 2 items, and `holds` with this one number gives an entry with the names of both runs

#### Scenario: Names of runs with the entropy of a secret
- **WHEN** two items of `acme/github-workflows` send a lesson, and the names of their runs have 4.5 bits or more for each character
- **THEN** the entry is there after the first run of the review, and the next run can approve and publish it

#### Scenario: Not each run agrees
- **WHEN** 5 runs of 5 items sent 4 texts, the second text came from two of them, the fourth one had no place, and the model names the first two variants
- **THEN** the links name 3 runs, and neither the run of the third variant nor the run in `unread`

### Requirement: The flags of 2 items make a case of their entry
An approved entry with `wrong` flags of 2 items or more SHALL be a case of the class `due`, one case also when its `review_by` is past, with the request and the verdicts of a due entry. A flag SHALL mean the entry of the scope of its run, and with none there the entry of the owner scope. A flag on a decision, or on an entry that is not active and approved, SHALL make no case.

#### Scenario: A flagged entry
- **WHEN** 2 items flag an approved insight that is not due, one of them in two attempts
- **THEN** the review makes one call, `holds` gives `confirm`, `changed` gives `stale`, and the flags go

#### Scenario: An entry of the owner
- **WHEN** 2 items flag an entry that only the owner scope holds
- **THEN** the verdict changes that entry, and the flags of each repository go

#### Scenario: An entry that no review can change
- **WHEN** 2 items flag a decision, a stale entry, a refused entry or an id that no scope holds
- **THEN** the review makes no call, and the flags end with their 7 days

### Requirement: A verdict takes the judged runs and no other
In mode `on` a verdict SHALL take the runs that the review read out of the pending record in one transaction, after the store holds the proposal of the curator. A run that came during the call SHALL stay with its text, and the field SHALL keep its end. With no verdict the record SHALL stay. A topic that lost a text during the call SHALL get no verdict, with the reason `changed`.

#### Scenario: A lesson comes during the call
- **WHEN** a third run sends a new text, or a text that the model reads, while the model answers `holds` or `different`
- **THEN** the field holds the third run and its text only, with the end that it had

#### Scenario: A flag comes during the call
- **WHEN** a third run flags the entry while the model answers
- **THEN** the field holds the flag of the third run only

#### Scenario: A purge during the call
- **WHEN** the field of a topic goes while the model answers `holds`
- **THEN** the store gets no entry, and the log line holds the reason `changed`

#### Scenario: One text goes during the call
- **WHEN** the record of a topic loses one of its 2 texts while the model answers `holds`
- **THEN** the store gets no entry, the other text stays, and the log line holds the reason `changed`

### Requirement: A proposal that the store refuses is no verdict
When the store refuses the proposal of a verdict, the log line and the counter SHALL hold the verdict `none`, and the reason SHALL be the answer of the store, such as `refused:entropy`. When the store has no room, or its server is too old, the proposals of jobs behind the verdict SHALL stay. When a rule refuses the proposal, the judged runs SHALL go, because the rule refuses it each day.

#### Scenario: The store has no room
- **WHEN** the pending hash of the curator or the memory of the store is full
- **THEN** the topic stays as it is, and the log line holds the verdict `none`

#### Scenario: A rule refuses the proposal
- **WHEN** a person gave a run a name that the gate takes for a secret, and the model answers `holds`
- **THEN** the log line holds the verdict `none` and the reason `refused:entropy`, the topic goes, and the next run makes no call
