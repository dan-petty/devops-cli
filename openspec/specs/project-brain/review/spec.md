# project-brain/review Specification

## Purpose

The daily review of the durable entries by a model: the cases and their slots, the replies that count, what code decides and the model does not, which text goes to the model, the modes, the limits of a run, and the run log. The verdicts themselves are in `project-brain/verdicts`.

## Requirements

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

### Requirement: The topics come after the approvals and the claims
The order of the classes SHALL be `approval`, `conflict`, `due`, `topic` and `pair`, so a topic takes no slot, no spend and no request of an entry that waits or of a claim. The one exception is the rest of a class that ended after a failed try, which comes after the last class.

#### Scenario: Topics with no valid reply
- **WHEN** the model gives no valid reply for 9 topics, and an entry that waits, a conflict and a flagged entry are cases of the same run
- **THEN** the other three cases get their calls, and the topics use only the spend that these leave

### Requirement: The order of the cases comes from the date and the ids
In each class the review SHALL order the cases that have no failed try by a hash of the UTC date and the ids of the case. Two runs of one day SHALL have the same order, and the order SHALL change with the date.

#### Scenario: The next day
- **WHEN** a test runs the review two times on one day and one time on the next day, with fewer slots than cases
- **THEN** the two runs of one day judge the same cases in the same order, and the run of the next day has another order

### Requirement: A verdict follows from the findings of a rubric
A reply on an entry SHALL hold findings with a rule, a severity and a quote. A `blocker` or `major` finding of `command`, `access`, `send_data` or `open_url` SHALL give `refuse`, one of `private_data`, `vulnerability` or `personal_data` SHALL give `approve`, and no such finding SHALL give `publish`. A reply whose verdict does not follow from its findings SHALL be a broken reply.

#### Scenario: A verdict that does not follow
- **WHEN** the model gives `publish` with a `blocker` finding of `command`, or `refuse` with no finding
- **THEN** the reply goes back to the model one time, and a second such reply gives no verdict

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

### Requirement: No verdict makes a private entry public
The review SHALL change a `publish` into an `approve` when `publish_rule` of the writer refuses to publish the entry: a private entry of a person, a mark, private data, or a repository that GitHub does not report as public. The log line SHALL name the rule as `writer:<rule>`. The writer SHALL check the same rule again. The entries of a scope whose visibility is unknown SHALL wait.

#### Scenario: A publish of a closed entry
- **WHEN** the model gives `publish` for an entry with `gate_private`, with a mark, or with a link to a private repository
- **THEN** the entry gets `review_state` `approved` and stays `private`

#### Scenario: GitHub does not answer
- **WHEN** the visibility of the repository of a scope is unknown
- **THEN** the review makes no call for the entries of the scope that wait for approval, the line of the run counts them as `github`, and the result is `partial`

### Requirement: Code picks the entry of a pair that ends
The relation `different` SHALL give the op `distinct`, `conflict` SHALL give `conflict`, and `same_need` SHALL give `supersede` of one entry. Code SHALL keep a decision before another kind, then a public entry, then the entry with the newer text. Two decisions of one need SHALL get the op `distinct`. In mode `on` a pair SHALL be a case only when both entries are approved.

#### Scenario: Two entries of one need
- **WHEN** the model gives `same_need` for an insight and a decision
- **THEN** the insight gets the state `superseded` with the decision in `superseded_by`, and a curator `restore` gives it back as it was

#### Scenario: Two decisions
- **WHEN** the model gives `same_need` for two decisions
- **THEN** no entry ends, and both get the label of a pair that is distinct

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

### Requirement: Mode plan writes verdicts to the run log only
In mode `plan` the review SHALL judge the stored entries and those that the accept step would write, SHALL write each verdict to the run log, and SHALL write no entry, no proposal and no label. The entry of a note whose tombstone waits SHALL be no case. The log line of the run SHALL say that the mode remembers no verdict. Mode `off` SHALL make no call.

#### Scenario: A plan run
- **WHEN** a test runs the review in mode `plan` over an entry that waits, a pending proposal and a pair
- **THEN** the log holds one `brain_review` line for each case, the `brain_review_run` line holds the note, and only the run record of the store changes

### Requirement: The limits of a run hold before each call
The review SHALL make a call only when its worst cost fits below the spend cap of the daily run, in mode `plan` and in mode `on`. A run SHALL end after 900 s, a request after 120 s, and a case with a request above 16,000 tokens SHALL get no call. A call with no reply, and a call of a model with no known price, SHALL count as the worst cost.

#### Scenario: The daily cap in mode plan
- **WHEN** a test runs the review in mode `plan` with 50 cases and a model whose calls cost 0.02 USD, with the cap at 0.10 USD
- **THEN** the recorded spend stays at or below 0.10 USD, and the run line holds `stopped_by` `spend`

#### Scenario: The time of a run
- **WHEN** the clock passes the time of the run after 2 cases
- **THEN** the review makes no third call, the verdicts of the 2 cases apply, and the result is `partial`

### Requirement: A model or a store that does not answer is a soft miss
When the model or `valkey-roadmap` does not answer, the review SHALL write one warning, make no more calls, end with the result `tempfail` and keep the exit code 0. The verdicts that it holds SHALL still apply when the store answers. A case with no verdict SHALL wait for the next run.

#### Scenario: The gateway goes away
- **WHEN** the gateway does not answer the second of 3 cases
- **THEN** the first verdict applies, the third case gets no call, the result is `tempfail`, and the command exits 0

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

### Requirement: The tree of the head commit decides which file a name means
A name SHALL be a `path:` link, an address of a file of the same repository on GitHub, or a path in the text of the entry. It SHALL mean the file at that path, else the one file whose path ends with it. A case with no file and no missing path SHALL get no call and take no slot, and the line of the run SHALL count it with the reason: `no_file` when no name means a file, and `no_part` when a file is there and gives no text about the entry.

#### Scenario: The forms of a name
- **WHEN** an entry names 4 files with a `path:` link, an address of its repository, the end of a path, and a name that one file has, and also names `same.txt`, which 2 files have
- **THEN** the request holds the text of the 4 files, and no text of the 2 files

#### Scenario: Due entries that name no file
- **WHEN** 60 entries are due and 10 of them name a file of the repository
- **THEN** the review judges the 10 entries, the other 50 take no slot, and the tree answers for all of them

#### Scenario: A file with no word of the entry
- **WHEN** a due entry names a file above 12,000 bytes that holds no word of the entry
- **THEN** the review makes no call for it, and the line of the run counts it as `no_part`

### Requirement: The request says nothing false about a missing path
The request SHALL name a path as `missing` only when it comes from a `path:` link or is a whole path to a file in the text, and when nothing in the whole tree has its last name. A folder that is there, a file that moved to another place, a name in another form and each path of a tree that GitHub cut SHALL be unknown, and the request SHALL not name them. A conflict whose files are all missing SHALL get no call.

#### Scenario: A folder link
- **WHEN** a due entry has the link `path:docs/sub/`, and the tree holds the folder `docs/sub`
- **THEN** `missing` does not hold the folder

#### Scenario: A moved file
- **WHEN** a due entry names `docs/moved.md`, and the tree holds `archive/moved.md`
- **THEN** `missing` does not hold the path

#### Scenario: A form that the parser does not know
- **WHEN** an entry names a file with an address of `raw.githubusercontent.com`, with a branch name that has a slash, or with a pattern such as `docs/*/x.md`
- **THEN** `missing` does not hold the file

#### Scenario: A tree that GitHub cut
- **WHEN** GitHub gives a tree with `truncated` true that does not hold the path of an entry
- **THEN** `missing` does not hold the path

### Requirement: A verdict on a claim quotes the entry and a file
Code SHALL find a quote of the entry, and a quote of a file with 8 characters or more, in the texts of the request, or the reply SHALL give no verdict. For a due entry `holds` SHALL give `confirm` and `changed` SHALL give `stale`. `gone` SHALL need no quote of a file but a missing path in the quote of the entry, and SHALL give `stale`. For a conflict the entry that does not hold SHALL get `stale`. `unclear` SHALL change nothing. The review SHALL send no `retire`.

#### Scenario: A claim that is still true
- **WHEN** the model gives `holds` for a due insight with a quote of the entry and of the file
- **THEN** the entry gets the time of the run in `last_confirmed_at` and a `review_by` 60 days later

#### Scenario: A file is gone
- **WHEN** the model gives `gone` for an entry with a quote that holds the missing path `docs/old.md`
- **THEN** the entry gets the state `stale`, and the log line holds the reason `gone: docs/old.md`

#### Scenario: Gone with no missing path
- **WHEN** the model gives `gone` with a quote that holds no missing path
- **THEN** the entry does not change, and the log line holds the reason `quote`

#### Scenario: An open conflict
- **WHEN** the model says that entry `a` holds, with a quote of entry `b` and of a file
- **THEN** entry `b` gets the state `stale`, entry `a` does not change, and the log line names `b` in `ends`

#### Scenario: Files that do not decide a conflict
- **WHEN** the model answers `unclear`, or quotes the entry that holds, or quotes a text that no file holds
- **THEN** both entries stay active, and the conflict stays open

### Requirement: Only checked text of a regular file goes to a model
The review SHALL read only a regular file of the tree. A case SHALL hold at most 4 files, 12,000 bytes of one file and 24,000 bytes in all, as parts of 40 lines. A larger file SHALL give the parts with the words of the entry. The gate of the store SHALL read each part with its path, and a part with a secret, an email address, a private name or a mark of an injection SHALL stay out, in a private repository too. The request SHALL say when a file is not whole.

#### Scenario: A link and a submodule
- **WHEN** an entry names a path that is a symbolic link or a submodule, an absolute path, or a path with `..`
- **THEN** the review reads no file for it

#### Scenario: A private name in a file
- **WHEN** lines 41 to 80 of a file hold a name that the private rule file matches
- **THEN** the request holds the lines 1 to 40 and `whole` false, and not the name

#### Scenario: Four lock files
- **WHEN** a due entry names 4 lock files of 10 KB
- **THEN** the request stays below 16,000 tokens, and the review makes the call

### Requirement: No claim is judged without the private rule file
When `roadmap.brain.private_rules_path` gives no rules, the review SHALL make no call for the classes `topic`, `conflict` and `due` and SHALL read no file, because the gate then finds no private name. The line of the run SHALL count the cases as `no_rules`, and the result SHALL be `partial`.

#### Scenario: The rule file is absent
- **WHEN** a run with a due entry and an entry that waits for approval has no private rule file
- **THEN** the due entry gets no call and no request goes to GitHub for it, and the other entry gets its verdict

### Requirement: A public entry gets files of a public repository only
A case with an entry whose visibility is `public` SHALL get files only when GitHub reports the repository as public. With an unknown visibility the case SHALL wait for a later run.

#### Scenario: A public entry of a private repository
- **WHEN** a due entry with the visibility `public` names a file of a repository that GitHub reports as private
- **THEN** the review makes no call for it, and the line of the run counts it as `private`

#### Scenario: A public entry of an unknown repository
- **WHEN** GitHub does not give the visibility of the repository of that entry
- **THEN** the review makes no call for it, the line of the run counts it as `github`, and the result is `partial`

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

### Requirement: No wait for GitHub goes past the time of the run
The review SHALL refuse a pause before a request and a wait before a retry that would end after the 900 s of the run, also at the read of a visibility. It SHALL then stop with the verdicts that it has, `stopped_by` SHALL be `rate_limit`, and the result SHALL be `partial` with the exit code 0.

#### Scenario: A quota that is spent
- **WHEN** GitHub refuses a read and its quota resets in 3,000 s
- **THEN** the review does not wait, the verdicts of the approvals stay, and the due entry waits for the next run

#### Scenario: No quota for the read of a visibility
- **WHEN** the quota is spent, and the first request is the read of the visibility for an entry that waits for approval or for a public due entry
- **THEN** `stopped_by` is `rate_limit`, the entry counts in `waiting`, and the process keeps no answer for the repository

### Requirement: A case with a failed try waits behind the other cases
A call that gives no valid reply about its case, also because of its time limit or a model that does not answer, SHALL be a failed try. The next runs SHALL judge such a case after the other cases of all classes, the oldest try first, with the slots, the requests and the spend that these leave. A valid reply SHALL clear the failed try, also when it gives no verdict. A new text of an entry SHALL have no failed try.

#### Scenario: Entries that never get a valid reply
- **WHEN** 3 entries that wait get no valid reply, and a good entry that waits, a due entry and a topic are cases of the same runs
- **THEN** each of the 3 good cases gets its verdict on the second day at the latest, in mode `plan` too

#### Scenario: A second try
- **WHEN** no other case waits, and the call of a case with a failed try gives a valid reply
- **THEN** the case gets its verdict, and the run line counts no failed case

#### Scenario: The failed cases take turns
- **WHEN** 3 entries that wait never get a valid reply, and a due entry had one failed try
- **THEN** the due entry gets its second call within the next 2 days

#### Scenario: A model that does not answer for one entry
- **WHEN** each call of one entry ends with no answer of the model, which ends the run
- **THEN** the next run asks for the other entries first

### Requirement: A class ends after its first failed try of a run
After the first failed try of a class in a run, the review SHALL go to the next class. The other cases of that class SHALL come after the last class and before the cases with a failed try of an earlier run. They SHALL get the slots, the requests and the spend that the classes leave. After a failed try in these two rounds, the round SHALL go on. A case that gets no call SHALL have no failed try.

#### Scenario: Many new entries with no valid reply
- **WHEN** 30 new entries that wait never get a valid reply, and a due entry and a topic are cases of the first run
- **THEN** the run asks for one of the 30 entries, for the due entry and for the topic, and then for more of the 30 entries until the spend cap stops it, in mode `plan` too

#### Scenario: A day of timeouts
- **WHEN** each call of a run has a timeout, and 2 entries that wait, 2 due entries and a topic are its cases
- **THEN** the run makes 3 calls, one for each class, and the next run with a model that answers judges all 5 cases, the 2 with no call first

### Requirement: The run record of the review keeps the failed tries
The run record of the review of each repository SHALL hold the ids of all cases with a failed try, of the owner scope too, in the field `failed`, in mode `plan` as in mode `on`. It SHALL hold no text of an entry and no case that is gone. The line `brain_review_run` SHALL count these cases by class in `failed`.

#### Scenario: The next run
- **WHEN** the calls of an entry of each of 2 repositories and of the owner scope give no valid reply
- **THEN** the run record of each repository holds the 3 ids, and the line of the run holds `failed` with 3 for `approval`

#### Scenario: A new text of an entry
- **WHEN** an entry with a failed try gets a new text
- **THEN** its case comes in the order of the day, and the record of the next run does not hold the old id
