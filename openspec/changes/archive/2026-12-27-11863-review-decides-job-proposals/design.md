# Design

## Context

Decision 4 of #9643 asks for "one merged entry with the agreeing run uids as support, or a refusal", and for a review of an entry that 2 job runs flagged. #9695 built the writer of these proposals, and #11742 the review of claims against the files.

## Decisions

### D1. Items count, and not runs

A second attempt of an item reads the same issue and starts from the same branch, so it repeats the error of the first one. The same holds for the implement run of an item that its stage run planned. So the count is over items. D9 of #9695 asks for this for the flags, and a lesson has the same problem.

The pending record holds the names of the runs. `item_of_run` reads the item from a name. It is beside `unit_name` and `adhoc_name`, which build the names, and a property test builds a name for each spelling of a repository. A run that a person started has no item in its name and counts as itself.

### D2. The new entry copies one lesson

The model gives no text. It names the variants that agree, by number, and quotes one of them. Code copies the variant with the quoted words, so the words that the model tied to a file are in the entry. A lesson with one more instruction than the others can agree and still not be copied, and the entry then waits for the rubric of an approval.

The id of the entry comes from the topic and the text. A broad topic, such as `check:tests`, can get a second lesson, which must not replace the first one. The pair class finds two near entries later. The same text gives the same id, so the store answers `known`, also for an entry that a review refused.

### D3. A run is a link

The links of the entry are `path:` for each file in the request and `run:` for each run that agrees. With the `path:` links, the review of the entry 90 days later reads the same files. A name of a run holds the repository and the number of the item, and no text.

The gate reads the links too, and its entropy rule took many names of runs for a secret: 53 % of 20,000 stage names of `github-workflows` and 68 % of its implement names. The proposal was then refused after each call. So the rule reads only the slug of the repository in a line that is `run:<name>` and nothing more. `slug_of_run` is beside `unit_name` and `adhoc_name`, and takes a full name only, with the exact length and alphabet of the hash. The slug stays in the text that the rule reads, so a secret in its place is found. Each other rule reads the whole line. The exception is in the gate and not in the writer, because the review and the step before a public entry read the links again.

### D4. Each valid answer decides

`different` and `unclear` refuse the lessons and need no quote. With `unclear` as no verdict, the same lessons would cost a call on each of the 7 days, and the files do not change much in this time. When the lesson is right, 2 later runs can send it again. For a flagged entry `unclear` changes nothing, as for a due entry, because the entry is there and has an approval.

### D5. What goes after a verdict

| Moment | Effect |
| --- | --- |
| The store has no room for the proposal of the curator, or its server is too old | The record stays for the next run |
| A rule refuses the proposal of the curator | The judged runs go, because the rule refuses it each day and each day costs a call |
| The run ends after the proposal and before the settle | The next run asks again, and the store answers `known` |
| The run ends after the settle and before the accept step | The proposal waits, and the next accept step decides it |
| A run sends a text during the call | Its name is not in the judged runs, so its variant stays |
| A purge takes the record during the call | The topic gets no verdict |

The settle removes names of runs, and not variants. So one rule holds for a new text, for one more run with a judged text, and for a flag, whose text is always the same.

### D6. The write of a run beside the review

`_job_topic` read the record in a scan, and its `MULTI` asked only if the field was there. A second writer between the two steps lost its text, or made the first one lose its text with the answer `known`. The write now reads the record again in its `WATCH` and tries 3 times, as each other write of the store does. When the field is gone, the text is a new proposal.

### D7. Three texts, and the runs with no place

A record has room for 3 texts. The name of a fourth run goes to the variant with the most runs, and the record now says that nobody can read the text of this run. The review does not count it and does not name it.

In the first two cases the log line and the counter hold the verdict `none`, and the reason is the answer of the store.

### D8. The topics come late

A call with no valid reply counts as the worst cost, about 0.03 USD, and the topic stays for the next day. As the first class, 3 such topics could take the whole cap of a day from each other class, for 7 days. So the order is `approval`, `conflict`, `due`, `topic`, `pair`. Such a topic now uses only what the entries that wait and the claims leave, and only the pairs come after it.

A class gives its free slots to the later classes only. With 15 slots for topics in this order, a day with no topic would judge 15 approvals in place of 30. Lessons of 2 items on one topic are rare, so `topic` has 5 own slots and `approval` 25. In the same way the own requests to GitHub are 20 for conflicts, 60 for due entries and 20 for topics.

### D9. The count of items goes to the model

Two items that send one text give one variant, and the model cannot see that two items agree. Each variant holds the count of its items, and the prompt says that one variant with 2 items agrees with itself. Without this a model can answer `different`, which deletes the lesson with the best agreement.

### D10. Each class is checked against what the model read

The review reads all entries at its start, and it runs the accept step after each verdict since #11742. This step also writes the texts that wait, so an entry of a later case can change before its verdict. The writer compares only the rev, and the rev of a text with no note does not cover the title. So an entry could get its judged body back with another title, and `publish` made this title public. Only the claims had a check.

| Class | What must be the same directly before the verdict |
| --- | --- |
| `approval`, `pair` | The rev and the fields of the request (`_shown`): kind, title, body and names of the links |
| `conflict`, `due` | Each field of the entry, because a `confirm` of an agent wins |
| `topic` | The texts of the judged runs are still in the pending record |

An entry in two pairs of one run gets a label from the first one. With each field in the check, the second pair would lose its verdict and cost a second call on the next day.

A text that waits at the check can still go before the verdict in the accept step, and the order of #11930 (each verdict before each text) closes this window.

## Rejected alternatives

- **The rev as the unit of agreement.** Two runs of a model write two texts, so a second run with an equal `rev` (`brain_store.rev_of`, a sha256 of the text) would almost never come.
- **A new text by the model for the entry.** Nothing proves a text that no run sent. `brain_review.py` takes no text from a reply in the other classes.
- **The item as a field of the proposal.** The payload of `propose` is in the 6 recorded writes of `sweep_sends_a_job_proposal` in `tests/fixtures/valkey/recorded_acl_exchanges.json`, and the name holds the item already.
- **A class of its own for the flags.** The issue asks for the slots and the rubric of the due entries, and a due entry with flags would be two cases.
- **A tool for the model that reads the store.** ADR 0061 forbids a tool beside the key of the App.

- **No entropy rule for links.** A `gh:` or `url:` link can hold a secret.

## Risks

- With the cap spent by approvals and claims each day, no topic gets a call. The line of the run counts the topics that wait.
- A person can write two issues that make two runs send the same wrong lesson. The lesson needs the words of a file at the head commit, and then the approval of a second rubric.
- A topic with 3 texts of one item has no room for the text of a second item until its 7 days end.
- The review names each run that agrees, up to 20 links. A topic with more runs names the first ones.
