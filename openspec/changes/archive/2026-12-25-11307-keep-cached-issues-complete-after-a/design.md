# Design

## Context

See `proposal.md` for why the cached issue is incomplete after a delivery. The state that shapes
the approach:

- `WebhookIssue` (`src/devops_cli/models/webhooks.py:88-107`) holds 8 fields of the payload, and
  `IssueRecord` (`src/devops_cli/roadmap/stores/store.py:877-899`) needs 12 more that the payload
  does not have: `id`, `milestone`, `author_association`, `author_login`, `created_at`, `closed_at`,
  `merged_at`, `comments`, `sub_issues`, `sub_issues_completed`, `parent` and `blocked_by`.
- `_keep_delivery_issue` (`src/devops_cli/server/routes/webhooks.py:330-343`) runs for each
  delivery of the roadmap consumer. It writes the issue of the payload with `remember_issue` for
  any event whose payload carries `issue`, which is `issues` and `issue_comment`
  (`webhooks.py:283-292`). A delivery of the issue that left the repository removes the entry
  instead (`webhooks.py:295-306`).
- A delivery whose sender is the bot of the App never reaches `deliver`: the route refuses it in
  the refusal of the consumer (`webhooks.py:464-473`), and `_remember_own_delivery_issue`
  (`webhooks.py:346-381`) is the one place that touches the cached issue and the item read model for
  it. It writes the issue record when `updated_at` is newer than the stored one, it calls
  `update_item_from_webhook` for an `issues` payload that carries no comment, and it skips the
  delivery when the payload carries a comment.
- `forget_issue` (`src/devops_cli/roadmap/stores/brain_issues.py:408-422`) removes one entry, sends
  no GitHub request, counts no result, and sends the removal only when the shared tier takes the
  entries of the repository from the process (`_refusal`, `brain_issues.py:305-366`). Its removal
  is one `UNLINK` of the key (`src/devops_cli/valkey/tiered.py:172-178`).
- The item read model of `valkey-roadmap` holds `item_hash_fields(record)`
  (`src/devops_cli/roadmap/stores/item_read_model.py:75-101`), which sets `milestone`, `created_at`,
  `parent`, `sub_issues`, `sub_issues_completed` and `blocked_by` from the record, so a delivery
  emptied those fields. `update_item_from_webhook` builds the record at
  `item_read_model.py:200-225`.
- The reader of the item read model skips a number whose hash holds no field
  (`src/devops_cli/server/roadmap_reader.py:359`), `get_item` answers None for an empty hash
  (`roadmap_reader.py:365-372`), and `list_repos` counts the open set with `SCARD`
  (`roadmap_reader.py:338`).
- The store writes a cached issue record only from a full issue read (`github_store.py:1307` and
  `:1370`) or from a write-through after a `PATCH` answer; those records hold each field.

## Goals / Non-Goals

**Goals:**

- No code path writes a cached issue record or an item hash from a `WebhookIssue` payload.
- A delivery costs no GitHub request, and the cost at the next read is written down.
- The item read model answers a read of a delivered issue with no entry, in place of an entry with
  default values.
- Each call with `fresh=True` is decided with evidence, and a comment above the call gives its reason.

**Non-Goals:**

- The cached pull request entry (`PullRequestRecord`, `brain_issues.py:104-116`) stays as it is.
  `pull_request_from_event` (`brain_issues.py:502-522`) fills each of its 8 fields from the payload
  (`WebhookPullRequest`, `models/webhooks.py:72-86`), so no field takes a default.
- No change of the `fresh=True` parameter of `item` and `issue` (`github_store.py:1282-1296`).

## Decisions

### A delivery removes the entry, and the cost is one issue read at the next miss

`_forget_delivery_issue(repo, payload)` removes the entry when `payload.issue` holds a number, and
the route calls it for each delivery that the roadmap consumer takes, whatever the event or the
action. A refused comment of another sender (`refuse_comment`) reaches no consumer, so its entry
stays. The
`issue_left` branch of `_keep_delivery_issue` disappears with it, and `_remember_delivery_issue`
and `issue_from_event` are deleted.

Cost in GitHub requests:

| Moment | Requests to GitHub |
| :--- | :--- |
| A delivery that writes, today | 0 |
| A delivery after this change | 0 (one `UNLINK` of the key, and one `GET` of the `valkey:roadmap:v1:issue` prefix when the process holds no visibility answer) |
| The next read of the issue after a delivery | 1 issue read (`store.issue` records a cache miss, `github_store.py:1299-1309`) |
| A read of the issue after a store read wrote the entry again | 0 |

The earlier write also cost 0 requests, but the entry it wrote held wrong values until its 1-hour
age ran out or a store revalidated it. With removal, the one request of the next read carries each
field, and the request falls on the first row that reads the issue, not on the route.

### The delivery of the App bot removes the entry too, also when it carries a comment

`_remember_own_delivery_issue` becomes `_forget_own_delivery_issue`. It removes the entry of
`payload.issue.number` with `forget_issue` and keeps no `updated_at` comparison and no early return
for a comment. When the payload carries no comment, it also calls
`update_item_from_webhook(repo, "issues", payload.action, payload)`, as
`_remember_own_delivery_issue` does today (`webhooks.py:374`), so the route also unlinks the item
hash on the own-write path that returns before `deliver`. Two reasons:

- A comment delivery carries the `issue` object of the issue, and a comment moves `updated_at` and
  may move the comment count. The entry must not stay after it.
- The comparison of `updated_at` exists only to decide whether to write a record that is now
  removed. With no write, the stored time decides nothing, and a delivery that finds no entry
  removes nothing.

`_own_write_refusal` keeps its answer `CONST_SERVICE_STATUS_OWN_WRITE`, the outcome `self` and no
Workflow, so the counters of the delivery do not change.

### `update_item_from_webhook` unlinks the item hash, and the open set follows the state

`update_item_from_webhook` sends `["UNLINK", key]` for each `issues` delivery whose issue carries no
pull request marker. It adds `["SREM", set_key, str(issue.number)]` for a delivery of an issue that
left the repository (`issue_left`, `item_read_model.py:195-199`) or whose state is `closed`, and
`["SADD", set_key, str(issue.number)]` for each other delivery, as today (`:216-221`). `_keep_delivery_issue` calls
it for each delivery of the roadmap consumer, and `_forget_own_delivery_issue` calls it for the
App-bot `issues` path that the route refuses before `deliver`. The webhook branch that builds an
`IssueRecord`, the helper `_webhook_labels` and the imports that only they use go.

The payload carries the state of the issue, so the open set takes no default value, and `list_repos`
counts it with `SCARD` (`roadmap_reader.py:338`). Without the two commands a closed issue would count
as open, and a new issue would not count, until the next listing round. A delivery of the App bot
starts no sweep, so that can take longer than one round. The reader drops the
row with no hash (`roadmap_reader.py:359`), and `get_item` answers None
(`roadmap_reader.py:365-372`), so the read model gives no entry and no wrong value. The cost is one
row absent from `list_items` and one count higher than the rows until the next listing round writes
the hash again — one sweep round of the Service, and the TTL of the hash is a further bound
(`ITEM_READ_MODEL_TTL_SECONDS`).

### The delta removes the two write requirements and adds a removal requirement

OpenSpec refuses a MODIFIED requirement that drops a scenario of the archived spec, and the
scenarios of the two requirements that this change replaces name the write: "A labeled issue event
writes the entry and creates a sweep" (`openspec/specs/roadmap-service-webhooks/spec.md:101`) and "A
newer own-write issue webhook updates the brain entry" (`:121`). The same holds for "Labeled
delivery updates the item hash" (`openspec/specs/roadmap-item-read-model/spec.md:21`). The delta
removes those three requirements with a reason and adds the requirements that hold the removal.
The two requirements whose scenario names do not state a write — "A delivery that says that an issue
left removes its entry" and "The brain holds the issue that a row reads" — change with RENAMED and
MODIFIED, and the visibility requirement changes with MODIFIED.

### The regression test lives in the tests of the webhook route

`tests/server/routes/test_webhooks_brain.py` holds the tests of the route and of the brain entry.
The new test stores a complete `CachedIssue` with `remember_issue(..., private=False)` (3 comments,
a milestone, a parent, a sub-issue count, an author login and an author association), sends a signed
`issues` delivery for the same issue with a newer `updated_at`, and then reads the issue with
`cached_issue`. It asserts None, and that the fake GitHub client records no request. On the tree
before the change the route overwrites the entry with a record whose `comments` is 0, `milestone`
is None, `parent` is None and `author_login` is None, so the read gives that record and the test
fails.

The test of the item read model, in `tests/roadmap/stores/test_item_read_model.py`, does the same
through `_keep_delivery_issue`: it writes a complete item hash with `write_listing_read_model`,
delivers, and asserts that the hash holds no field and that the open set keeps the number. On the
tree before the change the hash holds the defaults.

### The calls with `fresh=True` all stay, and each states another reason

The census: `git grep -n "fresh=True" src/devops_cli/roadmap src/devops_cli/commands
src/devops_cli/server` gives 25 lines in `src/devops_cli/roadmap` and 0 in `commands` and `server`.
`git blame` on each line gives the commit that added it, and no commit of that set writes the
webhook cache. Each reason below names what the read protects; a `fresh=True` read exists for the
webhook fault only where a caller must skip a record that a delivery wrote, and no such caller is in
the tree.

| Call site | Added by | Reason it stays |
| :--- | :--- | :--- |
| `checkout.py:184` `_read_target` | `e04d34574` | A poll row reads the item or the unplaced issue before it claims a check-out, so another lane's write is not overwritten. |
| `claim.py:277` `_item_or_candidate`, `claim.py:280` | `e04d34574` | The same read for a claim; it must see an item that another lane claimed. |
| `fix_checks_row.py:643` `_record_unit` | `d326bfdc2` | Reads the job record before it writes the unit record, so a record that another row wrote is kept. |
| `implement/implement.py:613`, `:615` `_named` | `f45be1edf`, `14e4116ce` | The round judges the item from GitHub, not from a cache (`implement.py:610-612`). |
| `implement/implement_phases.py:1013` `_record_skip` | `f45be1edf` | Reads the job record before it writes `skipped`, so a Job that a round already reported is left. |
| `implement/implement_submit.py:297` `_fresh` | `7179d2542` | Reads live state after a runner Job that another process ran. |
| `implement/implement_submit.py:1026` `_give_effort` | `4dea037f5` | Reads the item again before it writes the effort, so an item that a person changed or closed since the listing is left. |
| `intake/intake.py:2223` `_reconcile_changed_candidate` | `1d95c28e1` | Re-reads a newly filed issue after `RoadmapItemChangedError`, to see whether another writer placed it. |
| `repair.py:206` `_repair_one` | `8e6bd0408` | Reads the issue again before it rewrites the body (`openspec/specs/roadmap-repair/spec.md:99`). |
| `stage/stage_job.py:245` `check_in`, `:397` `known_job` | `7179d2542` | Reads the check-out that the Service wrote and the attempt of a stage Job that another process ran. |
| `stage/stage_job.py:340` `_return_for_split` | `7179d2542` | Checks the owner of the item after its return and before the release of the claim. |
| `stage/stage_job.py:428`, `:504` | `60db1a405` | Reads the job record to count the attempt across unit and row retries. |
| `stage/stage_job_phases.py:581` | `60db1a405` | The same attempt count at the start of the prepare phase. |
| `status_sync.py:176` `_read_back` | `7179d2542` | Checks a Status write against GitHub, not against the entry that the store wrote through (`openspec/specs/project-brain/shared-cache/spec.md:332`). |
| `status_sync.py:255` `sync_status` | `7179d2542` | Reads the item again before it writes the Status, so a change of a person or of another lane is left. |
| `status_sync.py:333` `clear_closed_labels` | `f91728a73` | Reads the closed state of the issue before it removes the labels (`openspec/specs/roadmap-item-labels/spec.md:419`). |
| `steps/premise.py:472` `_fresh_due_items` | `694b0c907` | Reads the item just before its verdict, because a repair writes the whole body and an old record would undo the edit of a person (#11348). |
| `stop_clear.py:227` `_clear_one` | `7179d2542` | Reads the item again before it clears a stop. |
| `task_publish.py:151` `_run_action` | `8e6bd0408` | Reads the target issue before it rewrites the body (`openspec/specs/roadmap-task/spec.md:21`). |
| `watch_row.py:1048` | `f45be1edf` | Reads the item to see whether another lane created a Job before it marks the pull request ready. |

The issue asks that each remaining call states its reason in a comment or a test. Each call gets a
one-line comment directly above its statement that starts with `# Fresh read:` and gives the reason of
the table in short words, for example `# Fresh read: another lane can claim the item between the
listing and this write.` The fixed start makes the rule checkable: the count of the comments is equal
to the count of the calls, whatever that count is when the work starts. A call that a later merge adds
to the tree gets the same comment and a row of the table.

## Risks / Trade-offs

- **A dashboard row is absent until the next listing round.** A delivery unlinks the item hash, so
  `list_items` skips the item and `get_item` answers None until a listing round writes it again. The
  row comes back with each field of the listing read, and the delivery that triggered the sweep
  makes a listing round due in that sweep.
- **One more issue read for each delivery.** The next read of an issue after a delivery is a miss
  and costs one request of GitHub. The route stays at 0 requests, so the request budget of a quiet
  repository moves only with the reads: a read after a delivery costs 1 request where it cost 0 before.
  That holds also after an own write, because its delivery removes the entry that the answer of the
  `PATCH` wrote.
- **The webhook no longer carries the labels of a delivery into the read model.** A person's
  `labeled` delivery now unlinks the row instead of setting the new label set; the row shows the
  labels of the next listing round. The trade is accepted: a wrong row that looks right is worse
  than a missing row.

## Rejected alternatives

- **Write each field of the record from the payload, and keep the stored value of the others.** The
  payload cannot show which stored field is still current: a delivery with a newer `updated_at` does
  not tell whether the comment count, the milestone or the parent moved, so both the kept and the
  default value can be wrong. Evidence: `WebhookIssue` holds 8 fields
  (`src/devops_cli/models/webhooks.py:88-107`) and `IssueRecord` needs 12 more
  (`src/devops_cli/roadmap/stores/store.py:877-899`).
- **Read the issue from GitHub inside the delivery.** It costs one request for each delivery of the
  Service, and the request would come from the webhook route, which today sends the visibility read
  of no repository (`webhooks.py:283-292`). The next read that needs the issue pays the one request
  instead.
- **Send only a `HDEL` of the fields that the payload lacks in the item hash.** The hash is written
  wholesale by `item_hash_fields` (`item_read_model.py:75-101`) and read wholesale by
  `_parse_item_hash`, so a hash with some fields missing is a row with empty values, not an absent
  row. `UNLINK` gives the read API no entry.
- **Take the number out of the open set on each delivery.** It makes `SCARD` of `list_repos`
  (`roadmap_reader.py:338`) count fewer open items than the repository has, for a number that is
  still open. The reader already drops a number whose hash holds no field
  (`roadmap_reader.py:359`), so the number stays.
- **Keep `issue_from_event` for the decode of the job record.** It has no caller once the two
  writers stop, and a public helper that builds an incomplete record invites the same defect again.
  `git grep -n "issue_from_event" src/ tests/` shows two callers of `webhooks.py` and one helper
  `_event` of `tests/roadmap/stores/test_roadmap_record_owner.py:134`, which the change deletes.

## Migration Plan

No stored data moves. Existing incomplete entries that a delivery wrote before this change stay
until their 1-hour age runs out or a store revalidates them; the first delivery for an issue removes
its entry at once, and a cache miss reads GitHub. No rollback step is needed.

## Open Questions

- A delivery that carries an issue of a repository whose visibility is private and whose process
  sends the `sweep` ACL user now removes the entry of the shared tier. The visibility rule of
  `forget_issue` already covers that case, and the new requirement of
  `roadmap-service-webhooks` states it. A reviewer may still want a runbook sentence for an operator
  who reads the shared tier of a private repository under that user.
