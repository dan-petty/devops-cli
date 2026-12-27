# Design

## Context

Decision 4.3 of #9643 asks for a rubric for due entries and one for open conflicts. #11723 left them out, because they need files of the repository. The template `brain-daily` has one container with the key of the GitHub App and the key of the model, and no checkout.

## Decisions

### D1. The files are data in the request

Code reads the files with the App and sends their text. The model answers one time and gets no tool.

ADR 0061 says that an agent with a shell runs in a container with no GitHub credential. A step with such an agent has three containers: `prepare`, `agent` and `publish`. The review needs no search: an entry that can be checked names its file. So the simpler form fits, and the threat is smaller. A text that misleads the model can change one verdict, and it can read no other file and send nothing.

The request does not hold the commit. The commit is in the case and in the log line. The response cache of the model client then answers an equal question at a later commit at no cost.

### D2. The tree decides what a name means

| Name in the entry | Meaning |
| --- | --- |
| `path:` link, or an address of the same repository with `/blob/` | The file at that path |
| A path in the text | The file at that path, else the one file whose path ends with it |
| A name with an extension | The one file of that name |
| An absolute path, `~`, a path with `..`, an address of another place | Nothing |

Only an entry of the tree with the mode `100644` or `100755` gives text. A link can point to a place outside the repository, and a submodule is another repository. A tree that GitHub cut does not prove that a path is absent or that a name is unique, so there only an exact path counts.

### D3. No verdict retires an entry

`retire` ends in a delete after 30 days, and nothing takes the delete back. It would need a proof that no file which the entry names is there, and a parser of free text cannot give it: an entry can name a file with an address of another host, with a branch that has a slash, or with a path that holds a space. So `gone` gives `stale`, and the log line names the missing files. The expiry retires an entry that is stale for 60 days, so a curator has 90 days to restore it, and not 30.

A path is `missing` when the entry gives it as a whole path, in a plain form, and nothing in the whole tree has its last name. A file with that name at another place can be the same file after a move, so the path is then unknown, and the request does not name it. An address of GitHub never gives a missing path, because a branch in it can hold a slash. To tell the model the new place would need a rule for two files of one name, and an unknown name costs only a later verdict.

A missing path can be an example, such as `path/to/file.py`. The prompt says so, and the model decides if the claim needs the file. The history of git could tell an example from a deleted file. It costs one request for each path in each run, and it cannot tell a moved file from a deleted one.

### D4. What stays out of a request

| Text | Rule |
| --- | --- |
| A file of a private repository for a public entry | The visibility on GitHub must be public. With an unknown one, the entry waits for a later run. |
| A part of a file with a secret, an email address or a private name | `gate_text` reads each part of 40 lines with the path of the file. A refusal, a rule of the private rule file and a private host keep the part out, in a private repository too. |
| Each file, when the private rule file is absent | The gate then finds no private name, so the two classes make no call. |
| A part with a mark of an injection | It stays out. |
| A part of a file that git holds and that the private rules exclude from a public place | The same rule holds it out. |

One refused part does not close the whole file. The request then says that the file is not whole, and the prompt tells the model to answer `unclear` when the part that decides is missing. In 399 files of this repository, 3.4 % of the 3,711 parts stay out: 1.8 % for a private name or host, 1.5 % for a refusal of the gate (above all a text that looks like a secret), and 0.05 % for a mark of an injection.

No pattern finds a name of a person or a phone number, so these go out with the part.

The entry itself keeps the rule of #11723: a private name in the text of a private entry is no reason to refuse the call.

### D5. The limits

| Limit | Value | Reason |
| --- | --- | --- |
| Files of a case | 4 | Each one keeps room for 6,000 bytes when all 4 are large |
| Bytes of a file | 12,000 | About 3 parts of dense code, or a small file as a whole |
| Bytes of a case | 24,000 | About 6,000 tokens of code, and 12,500 of a lock file, which has the most tokens for a byte (0.52). The limit of a request is 16,000 |
| Requests to GitHub of a run | 40 for `conflict`, 60 for `due` | A small part of the 5,000 an hour of the App |

A file above its limit gives the parts with the best BM25 score for the words of the entry. The files of the two entries of a conflict take turns, so an entry that names many files leaves room for the other one.

The conflicts come before the due entries, in the slots and in the requests, and each class gets what the class before it leaves free. One budget for both let 25 due entries with example paths keep each conflict from its files each day.

### D6. An entry with no file takes no slot

The slots limit the cost, and an entry with no file costs no model call. So the review reads the files of a class in the order of the day until the slots are full. The function that shared the slots before the run is gone, because the number of cases is not known then.

### D7. GitHub that does not answer

One file that GitHub refuses leaves out the entries that name it. After 3 failures in a row the run asks the repository no more, so an outage costs little time. The other classes go on, the result is `partial`, and the exit code is 0. The entries keep their `review_by`, so the next run reads them again.

A quota of GitHub can take an hour to reset, and the limiter waits for it. The step has 900 s and the pod 3,000 s for all steps. So the step gives the limiter its end, in a context variable, because each owner has a limiter of its own. A pause or a retry past that end raises, and the step ends with its verdicts. An end inside another end cannot be later than the outer one.

The check of a visibility takes a failed read as the answer `unknown` and keeps it for 60 s. That answer would hide the limit: the approvals would drop out of the run, and a `publish` of an entry that names a second repository would become a final approval as private. So the check raises a rate limit for a caller that set an end, and each other caller gets `unknown` as before.

### D8. A change during the call wins

The writer compares the rev of the entry that a verdict changes. The rev is a hash of the text, so it does not show a `confirm`, and a `stale` names no second entry. The review reads the entries of the claim again directly before it sends the verdict, compares the whole records, and runs the accept step at once. The time in which a change can still be lost is that of two calls of the store, not that of the run. A check in the writer would close it. It needs a new field in the proposal and in its record schema.

A verdict whose accept step failed waits for the next one, which can come a day later. The accept step decides the proposals in the order of their time, and `confirm` also takes a stale entry, so a later `confirm` wins over a `stale` that waits. A rule that refuses a `stale` when `last_confirmed_at` is later than the verdict would be wrong: a `confirm` gets the time of the accept step, so an earlier `confirm` of the same step would stop a later `stale`.

## Rejected alternatives

- **Three phases with a file tool.** Two more containers, a clone of each repository and a file format between them, for a question whose files the entry names. It is the right form when an entry must be checked by a search.
- **A vector search over the repository for entries that name no file.** The index can be older than the commit, and a passage that is near says nothing about a claim that is absent. Such an entry stays due.
- **The whole file or nothing.** 417 of the 1,150 Python files in `src/` are larger than the limit of one file.
- **A mark in the store for an entry with no file.** It would be a second state that decides what a later run skips. The count in the run line shows the size of the group.
