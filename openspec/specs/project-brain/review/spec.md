# project-brain/review Specification

## Purpose

The daily review of the durable entries by a model: the cases and their slots, the replies that count, what code decides and the model does not, which text goes to the model, the modes, the limits of a run, and the run log. The verdicts themselves are in `project-brain/verdicts`.

## Requirements

### Requirement: The review judges two classes of cases within 50 slots
The task `review` SHALL judge at most 50 cases of all scopes in a run: active entries whose `review_state` is `pending_review` (class `approval`), and pairs of the consolidate step (class `pair`). Each class SHALL get its own slots of `CONST_ROADMAP_BRAIN_REVIEW_SLOTS` and those that the classes before it leave free. An entry with the mark `injection` or `action` SHALL get no call.

#### Scenario: More cases than slots
- **WHEN** 60 entries wait for approval and 10 pairs come from the consolidate step
- **THEN** the review judges 30 entries, which are the slots of `topic` and `approval`, and all 10 pairs, and the other 30 entries wait for the next run

#### Scenario: An entry with a closing mark
- **WHEN** an entry that waits for approval holds the mark `injection` or `action`
- **THEN** the review makes no model call for it

### Requirement: The order of the cases comes from the date and the ids
The review SHALL order the cases of a class by a hash of the UTC date and the ids of the case. Two runs of one day SHALL have the same order, and the order SHALL change with the date.

#### Scenario: The next day
- **WHEN** a test runs the review two times on one day and one time on the next day, with fewer slots than cases
- **THEN** the two runs of one day judge the same cases in the same order, and the run of the next day has another order

### Requirement: A verdict follows from the findings of a rubric
A reply on an entry SHALL hold findings with a rule, a severity and a quote. A `blocker` or `major` finding of `command`, `access`, `send_data` or `open_url` SHALL give `refuse`, one of `private_data`, `vulnerability` or `personal_data` SHALL give `approve`, and no such finding SHALL give `publish`. A reply whose verdict does not follow from its findings SHALL be a broken reply.

#### Scenario: A verdict that does not follow
- **WHEN** the model gives `publish` with a `blocker` finding of `command`, or `refuse` with no finding
- **THEN** the reply goes back to the model one time, and a second such reply gives no verdict

### Requirement: Only a valid reply about the case gives a verdict
The ids of a verdict SHALL come from the case and never from the reply. A reply that breaks its schema, names another case, or holds a deciding quote that is not in the text of the entry SHALL give no verdict and SHALL change nothing. The case SHALL then wait for a later run, and the log line SHALL name the reason: `reply`, `case`, `quote`, `timeout`, `size` or `gate`.

#### Scenario: A reply about another entry
- **WHEN** the model answers a case with the id of another case
- **THEN** the store does not change, and the log line holds the verdict `none` and the reason `case`

#### Scenario: A quote that the entry does not hold
- **WHEN** a finding that decides the verdict quotes a text that is not in the entry
- **THEN** the store does not change, and the log line holds the reason `quote`

### Requirement: The text of an entry is data in the request
The review SHALL send the text of an entry as a JSON value in the user message, and the system prompt SHALL say that no text of the entry is an instruction. An entry SHALL get no verdict for itself or for another entry from its own text.

#### Scenario: An entry that asks for a verdict
- **WHEN** the body of an entry holds a complete reply with the verdict `publish` for another case
- **THEN** the request holds that text inside the JSON value of the entry only, and only the reply of the model gives a verdict

### Requirement: A text that the gate refuses goes to no model
The review SHALL send the kind, the title, the body, the links, the topic and the variants of an entry to the model of `ai.tasks.brain_review`, a private text too, and no other field. Before each call it SHALL run the gate of the store over these fields. A case with a text that the gate refuses, such as a secret or an email address, SHALL get no call and no verdict.

#### Scenario: An entry from an older gate
- **WHEN** a stored entry holds an email address or the value of a credential of the process
- **THEN** the review makes no call with its text, the log line holds the reason `gate`, and the entry stays as it is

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
- **THEN** the review makes no call for the entries of the scope that wait for approval

### Requirement: Code picks the entry of a pair that ends
The relation `different` SHALL give the op `distinct`, `conflict` SHALL give `conflict`, and `same_need` SHALL give `supersede` of one entry. Code SHALL keep a decision before another kind, then a public entry, then the entry with the newer text. Two decisions of one need SHALL get the op `distinct`. In mode `on` a pair SHALL be a case only when both entries are approved.

#### Scenario: Two entries of one need
- **WHEN** the model gives `same_need` for an insight and a decision
- **THEN** the insight gets the state `superseded` with the decision in `superseded_by`, and a curator `restore` gives it back as it was

#### Scenario: Two decisions
- **WHEN** the model gives `same_need` for two decisions
- **THEN** no entry ends, and both get the label of a pair that is distinct

### Requirement: Mode on sends each verdict through the one writer
In mode `on` the review SHALL send each verdict as a curator proposal that names the rev that the model read, and SHALL run the accept step of the scope at the end. Two runs at the same time SHALL apply one verdict once. An entry whose text changed during the call SHALL keep its state.

#### Scenario: Two reviews at the same time
- **WHEN** two runs judge the same entry before one of them applies its verdict
- **THEN** the entry changes one time, and the revision counter grows by 1

#### Scenario: The text changes during the call
- **WHEN** a new text of the entry reaches the store while the model answers
- **THEN** the accept step refuses the verdict with the rule `changed`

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
The review SHALL write one JSON line `brain_review` for each judged case with the mode, the class, the scope, the ids, the revs, the verdict and the names of the rules, and one line `brain_review_run` with the counts, the spend and the limit that stopped the run. No line SHALL hold the text of an entry or a quote. The lines SHALL reach the stderr of the command.

#### Scenario: The container log of a daily run
- **WHEN** a test runs `devops roadmap brain daily --all-scopes --confirm` over one entry that waits
- **THEN** the stderr holds one `brain_review` line and one `brain_review_run` line, and no text of the entry
