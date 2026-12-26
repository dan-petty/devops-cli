# Design

## Context

Decision 4.3 of #9643 (`openspec/changes/archive/2026-12-13-9643-hosted-shared-project-brain/design.md`) puts an agentic review into `brain-daily`. #9640 left it out, because `write_entries` raises for each op other than `add` and `update`, so no verdict can be applied. This change (#11728) builds the part that the review needs first: the writer that applies a verdict. The review that makes verdicts is #11723.

### What decision 4.3 asks for

| Part | Asked for | Built here |
| --- | --- | --- |
| Slots | At most 50 items a run in 4 classes: job topic groups from 2 or more runs (15), entries that wait for approval (15), due entries and entries with `wrong` flags from 2 job runs (15), pairs and open conflicts (at least 5). An unused slot goes to the next class. | No, #11723 |
| Rubrics | One for each of: approval and public, a job topic group, a due entry, a pair, an open conflict. | No, #11723 |
| Model | A Pydantic AI agent in the form of `refine.judge`, of a different family from the writer of the entry. A private entry goes only to a group that SECURITY.md rule 13 allows. | No, #11723 |
| Verdicts | Approve, approve as public, refuse; one merged entry of a topic, or a refusal; `stale`, `retire` or `confirm`; same need, conflict or different. | The op of each verdict |
| Writer | Verdicts arrive as curator proposals, and accept applies them in mode `on` in the same run. | Yes |

### What the verdicts need from the writer

- **Approval:** `review_state` gets `approved` or `refused`, and `visibility` gets `public` only after an approval as public (decisions 2, 4.2 and 8).
- **Due entry:** the state gets `stale` or `retired`. A confirm sets `last_confirmed_at` to now and `review_by` to now plus the interval of the kind: 60 days for an insight or an environment entry, 90 days for a reference or a lesson, none for a decision (decisions 4.3 and 7).
- **Pair:** the id of the other entry goes into `distinct_from` or `conflict_with` on both entries, at most 20 ids in each (decisions 2 and 4.3). Two entries of the same need have no label in the design: the entry that loses is superseded.
- **Reversal:** a curator `restore`, or a later `confirm` of a stale entry, reverses the end of an entry (decision 9). An entry retired for 30 days is deleted, so a retire is reversible for 30 days.
- **Decision entries:** no brain run retires, supersedes or merges one (decision 3).
- **Merged topic entry:** a curator `add`, which the accept step writes today.

### Left out, because decision 4.3 does not ask for it

- The op `merge`. Only the weekly curate step of decision 9 proposes it. The writer still raises for it.
- The feedback ops of a workstation and of a job (`tombstone`, `stale`, `wrong`, `confirm`). They stay in their pending hashes. The rules of decision 9 and the third slot class read them.
- A deny of the reason `wrong`. The design names the reason, and names no verdict that writes it.

## Decisions

### D1. A verdict is a curator op, and `write_entries` stays the one writer

`VERDICT_OPS` holds `approve`, `publish`, `refuse`, `stale`, `retire`, `supersede`, `confirm`, `restore`, `distinct` and `conflict`. The rights row of the curator gets the 4 that it lacks: `refuse`, `stale`, `distinct` and `conflict`. `accept_proposals` gives a pending verdict of the curator hash to `_decide`, as it does with a content op, and `write_entries` applies it. So the source scan of the writer callers stays as it is. The writer raises for a verdict op of another origin class, for `merge`, and for `retire` or `supersede` of the kind `decision`. `propose` refuses the last one, so no pending record stops the run of each day. An entry that became a decision after the verdict gives the rule `decision` and no write.

A verdict carries no text into an entry: the writer ignores its title and its body.

### D2. A verdict names the rev that it judged

A request gets `target_rev`, and for `supersede`, `distinct` and `conflict` also `other` and `other_rev`. The writer reads the stored records inside its `WATCH` and applies the verdict only when each rev is the one that the verdict names. So a verdict on a text that changed, on an entry that is gone, or with no rev changes nothing. The names go into the hash of the proposal id: a second equal verdict is the same pending field, and a verdict on a new text is a new one.

### D3. Each op has a precondition, so a verdict applies once

| Op | Needs | Sets |
| --- | --- | --- |
| `approve`, `publish`, `refuse` | `review_state` is `pending_review` | `review_state`, `visibility` |
| `stale` | state `active` | `stale`, `invalid_at` |
| `retire` | state `active` or `stale`, no decision | `retired`, `invalid_at` |
| `supersede` | as `retire`, and the other entry is `active` and not the same one | `superseded`, `superseded_by`, `invalid_at` |
| `confirm` | state `active` or `stale` | `active`, `last_confirmed_at`, `review_by` |
| `restore` | state `stale`, `retired` or `superseded` | `active` |
| `distinct`, `conflict` | the label is new on one of the entries, and each list has room | the label on both entries |

The transaction that writes the entry deletes the pending field. A second run that holds the same verdict finds no pending field, or an entry that no longer meets the precondition. A second `confirm` only moves its dates.

`confirm` and `restore` remove `invalid_at` and `superseded_by`. No op removes text, links, `review_state` or `visibility` from an entry that ends, so `restore` gives back the entry as it was. A content write to an entry that ended makes it active, as today, and now also removes the two fields.

### D4. `publish` checks privacy again at the write

The review is a model, so its verdict is no privacy control (SECURITY.md rule 14). The writer refuses `publish` when one of these is true:

- `gate_private` is set, or the entry holds a mark;
- the gate of #9687 refuses, marks or finds private data in a text of the stored entry. The writer reads each text of the record, so a field of a newer release is checked too;
- the private rule file is missing or empty (`public_allowed` is false);
- the entry names a repository that the caller does not give in `public_repositories`: its scope, and each `gh:` link, address of GitHub and reference to an item or a commit (`owner/name#12`, `owner/name@0123abc`) in its text. `owner/name` alone is not read as a repository, because a path has the same form: the private rule file is the guard for such a name. The default is no repository, so a caller that says nothing makes no entry public. The accept step asks GitHub for each repository that the entry names and gives the public ones. An unknown visibility counts as private. The owner scope is no repository.

The writer reads the repositories from the entry inside its `WATCH`, so an entry whose links change after the accept step asked GitHub is refused.

Text of a job or curator entry goes through the gate as job text, which also finds a public IP address.

`roadmap.brain.private_rules_path` names the file. The manifests of this repository set none, so an installation that does not mount one refuses each `publish`. `approve` does not need the file.

### D5. A refused verdict is dropped with its rule

The rules are `missing`, `changed`, `decision`, `reviewed`, `state`, `other`, `labelled`, `labels`, `private`, `mark`, `gate` and `scope`. The accept step deletes the pending field of a verdict that does not apply, logs the rule in the `brain_accept` line and counts `refused_verdict`. The verdict is not tried again: the next review reads the entry as it is then.

### D6. Mode `plan` leaves a verdict alone

`plan_proposals` reads content ops only, as today. No code sends a verdict op yet, so the merge changes no entry in any mode.

## Rejected alternatives

- **A second writer function for verdicts.** ADR 0072 item 3 allows one function, and `test_only_the_accept_step_calls_the_writer_and_the_deny_functions` holds it.
- **A hash of the whole record in place of the rev.** One run can give two pair labels to one entry (the 5 nearest pairs can share an entry). The first label changes the record, so the second verdict would be refused.
- **`update` proposals that carry the new fields.** `_entry` sets `review_state` to `pending_review` and `visibility` to `private` for each content write. That rule keeps a new text out of public output, so a content write must not set them.
- **A check of privacy in the review only.** A model answer would then be the one guard of public output.
- **`ai.rag.scope.repository_visibility` for the scope.** It gives the visibility that the last ingest of the RAG index stored, so a repository that became private later still reads as public. `roadmap.stores.listing_shared.repository_visibility` reads GitHub with the App key that the pod holds, and gives `unknown` when the read fails.
