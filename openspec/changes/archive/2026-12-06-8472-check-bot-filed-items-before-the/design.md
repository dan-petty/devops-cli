# Design

## Context

`proposal.md` gives the problem. Three gates make the cycle:

- `src/devops_cli/roadmap/alternatives.py:868-874` `_is_eligible` holds `is_trusted(item)` and `is_approved(item)`, and `select_items` filters the store with it at `src/devops_cli/roadmap/alternatives.py:917`.
- `src/devops_cli/roadmap/trust.py:81-88` `is_approved` gives `True` for an item of a person, and for an item of a bot `refine.judge` `approved` plus a body that still hashes as `refine.body_hash` and `refine.section_hash` record.
- `src/devops_cli/roadmap/refine/refine.py:4758` runs the judge only when `is_ready` and `is_bot_filed(item)` hold, and `is_ready` needs `alternatives_gate` (`src/devops_cli/roadmap/refine/refine.py:2200`, read at line 4753).

The alternatives check writes a verdict, the body block, the record keys and a comment, and it writes no Status: `git grep -n "ItemField.STATUS" -- src/devops_cli/roadmap/alternatives.py` prints no line, and its one write of the body is `self._store.set_marks(outcome.item, marks, body=outcome.new_body)` at `src/devops_cli/roadmap/alternatives.py:2072`.

## Goals / Non-Goals

**Goals:**

- The alternatives row checks a trusted item of a bot before refine's review.
- Refine keeps setting a bot item Ready only on `approved`, and the stage and implement jobs keep needing the approval.
- One test states the new selection rule, offline, with no model and no network.

**Non-Goals:**

- No change to the order of the refine judge, and no second model call for an item that is not yet whole.
- No change to `is_approved`, to `alternatives_gate` or to the Ready gate.
- No backfill of the items that wait today: the first pass of the row checks them, and `--item` checks one of them at once.
- No new setting, record key, message, prompt or dependency.

## Decisions

- **Drop `is_approved` from `_is_eligible` and keep `is_trusted`.** The check sets no Status, so it is safe before the review. `is_trusted` stays the security control: the login of the Service App's bot or of `github-actions[bot]`, or the association of a person with write access (`src/devops_cli/roadmap/trust.py:75`). The change removes one condition and the import name at `src/devops_cli/roadmap/alternatives.py:226`.
- **Keep `is_approved` as it is.** The stage job reads it at `src/devops_cli/roadmap/stage/stage.py:516` and the implement job at `src/devops_cli/roadmap/implement/implement.py:350`. A second approval rule for the alternatives job would be a second answer to one question.
- **Let the recheck window bound an item whose review refused it.** `_is_due` (`src/devops_cli/roadmap/alternatives.py:877`) makes such an item due after `roadmap.alternatives.recheck_days`. The verdict names the tools; it approves nothing, so a second check writes a fresh verdict and no approval. Without this, a refused item keeps a stale check and refine can never set it Ready.
- **Replace the two tests of the alternatives reader in `tests/roadmap/test_roadmap_trust.py`.** The test at line 341 asserts that an edited body leaves an approved bot item out, which is no longer the behavior, so it goes. The test at line 355 states the new rule: the App item with no judge verdict, the App item with an approval and the `github-actions[bot]` item are checked, and the item of `dependabot[bot]` and of an outside account is not. `tests/support/roadmap_trust.py` keeps `approve` and `approval_of`.
- **State the new rule in the three documents and in the Purpose of `roadmap-author-trust`.** `openspec archive` keeps the Purpose of a spec that has one (`node_modules/@fission-ai/openspec/dist/core/specs-apply.js:266` warns `delta Purpose ignored`), so the sentence `The trust check of a job is the author rule and, for an item of a bot, the approval.` of `openspec/specs/roadmap-author-trust/spec.md` is edited in the tree.

## Rejected alternatives

- **Run the refine judge before the alternatives check.** It adds one model call for each bot item that is not yet whole, which is the 74 items of the live count of 2026-12-05 (97 in the triage data of 2026-12-04). The judge would also review a proposal that the verdict can still change: the judge reads `current_body` at `src/devops_cli/roadmap/refine/refine.py:4765` and `proposal` at line 4766, and the check writes its block into that body at `src/devops_cli/roadmap/alternatives.py:2072`.
- **Check a bot item only through `devops roadmap alternatives --item <n>`.** That path exists (`docs/commands/roadmap.md:87`) and needs no code, but it needs one command for each item, and it leaves the row's cycle in place for each new item that a bot opens.
- **Leave out an item whose `refine.judge` is `refused`.** `is_approved` is false for a refused item (`src/devops_cli/roadmap/trust.py:81-88`), so the row leaves it out today and its alternatives gate cannot become current again. Such an item would keep the cycle that this change removes.

## Risks / Trade-offs

- The alternatives model reads the text of a bot item before refine's review. Refine already sends that text to its model in the investigation of its round (`src/devops_cli/roadmap/refine/refine.py:4988` `_investigate`), and the login stays the control (`src/devops_cli/roadmap/trust.py:1-12`), so the change adds no new reader of the text.
- A bot item whose review refused it costs one check each `roadmap.alternatives.recheck_days` (30 by default).
- The first pass checks about 75 items at `roadmap.alternatives.first_pass_limit` 20 per round and about six rounds a day: under one day (`docs/roadmap/alternatives.md:183`). The round takes the lowest numbers first, so an unchecked item of a person waits behind the lowest numbers as it does today.

## Migration Plan

None. No record key, setting or manifest changes, and the change needs no data migration. After the release reaches the cluster, the row picks the bot items up in number order. A person or an agent can unblock #8090 before that with `devops roadmap alternatives --item 8090 --confirm`.
