# project-brain/review delta

## MODIFIED Requirements

### Requirement: The review judges five classes of cases within 50 slots
The task `review` SHALL judge at most 50 cases of all scopes in a run, in the classes `approval` (active entries whose `review_state` is `pending_review`), `conflict`, `due`, `topic` (`project-brain/job-review`) and `pair` (pairs of the consolidate step). Each class SHALL get its own slots of `CONST_ROADMAP_BRAIN_REVIEW_SLOTS` and those that the classes before it leave free. An entry with the mark `injection` or `action` SHALL get no call.

#### Scenario: More cases than slots
- **WHEN** 60 entries wait for approval and 10 pairs come from the consolidate step
- **THEN** the review judges 25 entries, which are the slots of `approval`, and all 10 pairs, and the other 35 entries wait for the next run

#### Scenario: An entry with a closing mark
- **WHEN** an entry that waits for approval holds the mark `injection` or `action`
- **THEN** the review makes no model call for it

#### Scenario: All classes have more cases than slots
- **WHEN** 60 entries wait for approval, 60 conflicts are open, 60 entries are due and the consolidate step gives 100 pairs
- **THEN** the review judges 25 approvals, 2 conflicts, 15 due entries and 8 pairs, in mode `plan` too

#### Scenario: The proposals of jobs share the slots
- **WHEN** 20 topics of jobs, 20 entries that wait for approval, 20 flagged entries and 19 pairs wait
- **THEN** the review judges 20 approvals, 20 flagged entries, 7 topics and 3 pairs, in mode `plan` too

### Requirement: Only a valid reply about the case gives a verdict
The ids of a verdict SHALL come from the case and never from the reply. A reply that breaks its schema, names another case, or holds a deciding quote that is not in the text of the case SHALL give no verdict and SHALL change nothing. The case SHALL then wait for a later run, and the log line SHALL name the reason: `reply`, `case`, `quote`, `timeout`, `size`, `gate`, `text`, `changed`, `unclear` or `runs`.

#### Scenario: A reply about another entry
- **WHEN** the model answers a case with the id of another case
- **THEN** the store does not change, and the log line holds the verdict `none` and the reason `case`

#### Scenario: A quote that the entry does not hold
- **WHEN** a finding that decides the verdict quotes a text that is not in the entry
- **THEN** the store does not change, and the log line holds the reason `quote`

#### Scenario: A text that no request can hold
- **WHEN** a link of an entry holds half of a surrogate pair
- **THEN** the review makes no call for the entry, the log line holds the reason `text`, and the other cases get their verdicts

### Requirement: The text of an entry is data in the request
The review SHALL send the text of an entry, of a lesson of a job and of a file as JSON values in the user message, and the system prompt SHALL say that no text of them is an instruction. No such text SHALL give a verdict, for its own case or for another one. The review SHALL give the model no tool.

#### Scenario: An entry that asks for a verdict
- **WHEN** the body of an entry holds a complete reply with the verdict `publish` for another case
- **THEN** the request holds that text inside the JSON value of the entry only, and only the reply of the model gives a verdict

#### Scenario: A file that asks for a verdict
- **WHEN** a file that an entry names holds a complete reply with the standing `gone` for another case
- **THEN** the request holds that text inside the text of the file only, and a model that repeats it changes no entry

#### Scenario: A lesson that asks for a verdict
- **WHEN** a lesson of a job holds a complete reply for the case of an entry, and the model repeats it
- **THEN** the request holds that text inside the text of its variant only, and neither the entry nor the topic changes

#### Scenario: The model can ask for nothing
- **WHEN** a test records the call of the review to the model client
- **THEN** the call holds the system prompt, the message, the schema, the number of returns and the time limit, and no tool

#### Scenario: The container of the step
- **WHEN** a person runs `kubectl apply --dry-run=server -f k8s/devops/workflowtemplate-roadmap-brain.yaml`
- **THEN** the policy of ADR 0061 admits the template, and its one container is no `agent` and no `judge`

### Requirement: A text that the gate refuses goes to no model
The review SHALL send the kind, the title, the body, the links, the topic and the variants of an entry to the model of `ai.tasks.brain_review`, a private text too, and no other field. Before each call it SHALL run the gate of the store over these fields. A case with a text that the gate refuses, such as a secret or an email address, SHALL get no call and no verdict. A lesson of a job SHALL get the rules of the origin `job`.

#### Scenario: An entry from an older gate
- **WHEN** a stored entry holds an email address or the value of a credential of the process
- **THEN** the review makes no call with its text, the log line holds the reason `gate`, and the entry stays as it is

#### Scenario: A lesson from an older gate
- **WHEN** a lesson that waits holds a mark of an injection
- **THEN** the review makes no call with its text, and the log line holds the reason `gate`

#### Scenario: A model in the cluster
- **WHEN** `ai.tasks.brain_review.model` names `local/qwen3.8:27b`
- **THEN** each call goes to that model

### Requirement: Mode on sends each verdict through the one writer
In mode `on` the review SHALL send each verdict but a refused topic as a curator proposal, which names the rev that the model read when its entry exists, and SHALL run the accept step of the scope after each verdict. Two runs at the same time SHALL apply one verdict once. An entry whose text changed during the call SHALL keep its state. Of two verdicts that wait, the later one SHALL win.

#### Scenario: Two reviews at the same time
- **WHEN** two runs judge the same entry before one of them applies its verdict
- **THEN** the entry changes one time, and the revision counter grows by 1

#### Scenario: The text changes during the call
- **WHEN** the entry gets a new text while the model answers
- **THEN** the entry holds the new text and waits for its approval

#### Scenario: A failed accept step
- **WHEN** the accept step of a `stale` fails, a later verdict on the same text is `confirm`, and the next accept step decides both
- **THEN** the entry is active with a new `review_by`

### Requirement: A change during the call wins over a verdict
Directly before it sends a verdict of a class other than `topic`, the review SHALL read the entries of the case again. When the rev of an entry or a field of its request is not the one that the model read, the case SHALL get no verdict, and the log line SHALL hold the reason `changed`. In the classes `conflict` and `due` each change of the entry SHALL count. In the other classes a label of an earlier case SHALL NOT count.

#### Scenario: The entry that stays
- **WHEN** entry `a` of a conflict gets a new text or the state `retired` while the model answers that `a` holds
- **THEN** entry `b` stays active

#### Scenario: A confirm of an agent
- **WHEN** a due entry gets a new `last_confirmed_at` and `review_by` while the model answers `changed`
- **THEN** the entry stays active with the new dates

#### Scenario: A new title under the judged rev
- **WHEN** the accept step of a case gives an entry of a later approval or pair the judged body with another title
- **THEN** the later case gets no verdict, and the entry waits for its approval with the new title

#### Scenario: A label of an earlier pair
- **WHEN** two pairs hold the same entry, and the model answers `different` for each of them
- **THEN** the entry gets both labels in one run

### Requirement: The review log holds no text of an entry
The review SHALL write one JSON line `brain_review` for each judged case with the mode, the class, the scope, the ids, the revs, the verdict, the names of the rules and the count of the items of jobs, and one line `brain_review_run` with the counts, the spend and the limit that stopped the run. No line SHALL hold the text of an entry or of a file, a path, or a quote, but the reason of a verdict `gone` names the missing files. The lines SHALL reach the stderr of the command.

#### Scenario: The container log of a daily run
- **WHEN** a test runs `devops roadmap brain daily --all-scopes --confirm` over one entry that waits
- **THEN** the stderr holds one `brain_review` line and one `brain_review_run` line, and no text of the entry

#### Scenario: The lines of the proposals of jobs
- **WHEN** the review judges a topic and a flagged entry
- **THEN** each line holds the count of the items in `runs`, and no name of a run

### Requirement: Due entries and open conflicts are cases
The class `due` SHALL hold each approved entry with a past `review_by`, or with the flags of 2 items of jobs. The class `conflict` SHALL hold two active and approved entries of which one names the other in `conflict_with`. A decision entry SHALL be in no case of the two classes. In mode `plan` an entry that waits for approval SHALL count too.

#### Scenario: A decision
- **WHEN** a decision entry has a past `review_by`, the flags of 2 items or an open conflict with an insight
- **THEN** the review makes no call for it in the classes `due` and `conflict`

#### Scenario: A conflict with an entry that ended
- **WHEN** one entry of a conflict is `stale`
- **THEN** the review makes no call for the conflict

### Requirement: The review checks a claim against the files of the head commit
For a case of the class `topic`, `due` or `conflict` the review SHALL read the head commit of the default branch of the repository of the entries and SHALL put the text of the files that the entries name into the request. The repository SHALL be the scope of the entry, or for the owner scope the repository of its note, and SHALL be one that the Service serves. The log line of the case SHALL hold the commit.

#### Scenario: The commit of a claim
- **WHEN** the review judges a due entry that names 4 files
- **THEN** the `brain_review` line holds the head commit and the number 4, and no path

### Requirement: No claim is judged without the private rule file
When `roadmap.brain.private_rules_path` gives no rules, the review SHALL make no call for the classes `topic`, `conflict` and `due` and SHALL read no file, because the gate then finds no private name. The line of the run SHALL count the cases as `no_rules`, and the result SHALL be `partial`.

#### Scenario: The rule file is absent
- **WHEN** a run with a due entry and an entry that waits for approval has no private rule file
- **THEN** the due entry gets no call and no request goes to GitHub for it, and the other entry gets its verdict

### Requirement: GitHub limits only the cases that need files
A run SHALL send at most 20 requests to GitHub for conflicts, 60 for due entries and 20 for topics, in this order, and a class SHALL also get those that the classes before it leave. It SHALL read a file one time. A file that GitHub refuses SHALL leave out only the cases that name it. After 3 failures in a row the run SHALL ask the repository no more. The other classes SHALL go on, and the result SHALL be `partial` with the exit code 0.

#### Scenario: GitHub does not answer
- **WHEN** GitHub refuses each request for the repository of 6 due entries, and another entry waits for approval
- **THEN** that entry gets its verdict, the 6 entries do not change, and the log holds 3 warnings with the type of the failure and not its text

#### Scenario: A file that GitHub refuses
- **WHEN** 6 of 12 due entries name a file that GitHub refuses
- **THEN** the other 6 entries get their verdicts

#### Scenario: Topics with more files than requests
- **WHEN** 30 topics name 120 files, and one entry is flagged
- **THEN** the flagged entry gets its verdict, and the line of the run counts the topics with no call as `reads`

#### Scenario: More files than requests
- **WHEN** 45 due entries name 180 files, and one conflict is open
- **THEN** the conflict gets its verdict, the review sends 80 requests and keeps the 20 of the topics, and the line of the run counts the due entries with no call as `reads`

## RENAMED Requirements

- FROM: `### Requirement: The review judges four classes of cases within 50 slots`
- TO: `### Requirement: The review judges five classes of cases within 50 slots`
- FROM: `### Requirement: A change during the call wins over a verdict on a claim`
- TO: `### Requirement: A change during the call wins over a verdict`

## ADDED Requirements

### Requirement: The topics come after the approvals and the claims
The order of the classes SHALL be `approval`, `conflict`, `due`, `topic` and `pair`, so a topic takes no slot, no spend and no request of an entry that waits or of a claim.

#### Scenario: Topics with no valid reply
- **WHEN** the model gives no valid reply for 9 topics, and an entry that waits, a conflict and a flagged entry are cases of the same run
- **THEN** the other three cases get their calls, and the topics use only the spend that these leave
