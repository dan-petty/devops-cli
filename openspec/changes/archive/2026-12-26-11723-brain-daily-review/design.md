# Design

## Context

Decision 4.3 of #9643 (`openspec/changes/archive/2026-12-13-9643-hosted-shared-project-brain/design.md`) puts an agentic review into `brain-daily`. #9640 left it out, #11728 built the writer of the verdicts, and this change builds the review for the two classes that need only the texts of entries. #11742 builds the others.

### What decision 4.3 asks for

| Part | Asked for | Here |
| --- | --- | --- |
| Slots | 50 a run: topic groups (15), approvals (15), due and wrong entries (15), pairs and open conflicts (at least 5). A free slot goes to the next class. | The table with all 4 classes. The classes `topic` and `due` have no case before #11742. |
| Approval | A rubric with `approve`, approve as public, or refuse. | Yes |
| Pair | A rubric with same need, conflict or different. | Yes, for the 5 nearest pairs of each scope |
| Topic group, due entry, open conflict | A rubric each. | #11742 |
| Model | An agent in the form of `refine.judge`, of another family than the writer of the entry. A private entry goes only to a group that SECURITY.md rule 13 allows. | The form of `refine.judge`: a rubric prompt, findings with a severity and a quote, a schema. See D4 for the family. |
| Verdicts | Curator proposals that the accept step applies in mode `on` in the same run. | Yes |
| Mode `plan` | Verdicts go to the run log only. | Yes |

## Decisions

### D1. One review for all scopes, after all steps

The slots and the cap are limits of a run and not of a repository. A review in each repository step would give the first repository all of the money. So the command runs one review after the last step. The cases of all scopes go into one order, which comes from a hash of the UTC date and the ids. With a fixed order, mode `plan`, which remembers no verdict, would judge the same first cases each day.

A step with the exit code 75 makes the Workflow run the command again, at most 3 times. The command makes no review in such a run, so one day pays for one review.

### D2. The review is no security control

SECURITY.md rule 14 says that a model verdict protects nothing. Code holds each property that must be true:

| Property | What holds it |
| --- | --- |
| No private entry becomes public | `publish_rule` of the writer decides. The review asks it before it sends `publish` and sends `approve` when it refuses. The writer asks it again inside its transaction. |
| A broken reply changes nothing | The schema, the id of the case, and the quotes that must be in the text. |
| No text gives a verdict | The text is a JSON value of the user message. The ids of a verdict come from the case. |
| A verdict fits the text that the model read | The verdict names the rev, and the writer compares it inside its `WATCH`. |
| No secret and no email address goes to a model | The gate of the store reads each text again before a call. |
| No text of a deleted note goes to a model | A tombstone that waits (#11736) ends its entry for the plan too, so the review does not see it. |
| No unapproved text ends an entry | In mode `on` a pair needs two approved entries. |
| The model does not pick the entry that ends | Code keeps the decision, then the public entry, then the newer text. |

An entry with the mark `injection` or `action` gets no call: no digest and no page shows it in any review state, so a verdict changes nothing for a reader.

### D3. The verdict follows from the findings

The model gives findings and a verdict, and the schema refuses a reply in which the verdict does not follow from the findings. The error goes back to the model one time, as for each schema error. So a reply that says `publish` and reports a command never counts.

### D4. The task `brain_review` names the model

`ai.tasks.brain_review` sets the model. Its default is the model of `review`, DeepSeek through the gateway, because a new job starts on it (owner rule of 2026-11-16). An entry holds no name of the model that wrote it, so no code can compare the families. A person who wants another family sets it in the task.

So the text of an entry leaves the cluster, a private text too. SECURITY.md rule 13 lets project text go to a hosted provider, and never a secret or personal data. The gate refused these texts at the proposal. It reads them again before the call for two reasons: an entry can be older than a rule of the gate, and the gate of a workstation does not know the credentials of the pod. A request holds the kind, the title, the body, the links, the topic and the variants, and no client, session or date.

To turn that off, a person sets `ai.tasks.brain_review.model` to `local/qwen3.8:27b` in the Service config, and the review runs in the cluster. `roadmap.brain.mode: off` stops the whole daily run. A switch for the review alone is not needed, because the first setting covers the reason to have one.

### D5. The limits

- **Spend.** The review counts the worst cost of a call before it starts: the tokens of the request, the token limit of the reply, and at most 4 requests (one return, and one more try for a cut reply). The call goes out only when that fits below the cap. After the call, the ledger gives the true cost. A call with no reply, or of a model with no known price, counts as the worst cost, because a provider can bill it.
- **Time.** 900 s for the run and 120 s for a request. The pod has 3000 s for all steps.
- **Tokens.** An entry whose request is above 16,000 tokens gets no call. The log line holds the reason `size`.

### D6. The label rule of the consolidate step

`distinct_from` and `conflict_with` hold ids. The consolidate step left out an entry with any label, so one verdict on a pair took both entries out of each later pair. The step now leaves out only the pair whose entries name each other.

### D7. The lines reach the container log

`job_lines_to_stderr` writes the lines of a fixed list of loggers to stderr, and `devops_cli.roadmap.brain` was not in it. So no `brain_accept` line reached the container log. The verdicts of mode `plan` have no other place, so the logger is in the list now.

### D8. A soft miss

A store or a model that does not answer ends the review with `tempfail` and the exit code 0. The other steps did their work, and exit code 75 would run all of them again. `BrainTaskFailing` reports the result.

## Rejected alternatives

- **A verdict store for mode `plan`.** It would save calls, and it would be a second store that decides what a later run skips. The order of the day spreads the calls, and the response cache of the model client answers an equal request again.
- **Two calls for an entry, one for the approval and one for public output.** One rubric with two groups of rules gives both answers for half of the cost.
- **A probability of a decision model (`devops ai ask-jev`).** It gives no quote, so a person cannot check a verdict in the log.
- **An agent with tools.** The two classes need no file, and an agent that reads untrusted text gets no tool here.
- **A soft delete in place of `supersede`.** `restore` gives a superseded entry back, and no text is lost.
