# Proposal

## Why

An issue webhook delivery replaces a complete cached issue with an incomplete record, and the
Service and the roadmap jobs read the wrong values while the entry is fresh. `WebhookIssue` holds
8 fields of the payload (`src/devops_cli/models/webhooks.py:88`), and `issue_from_event`
(`src/devops_cli/roadmap/stores/brain_issues.py:425`) builds an `IssueRecord` from them alone. The
other fields take the defaults of `IssueRecord` (`src/devops_cli/roadmap/stores/store.py:877-899`),
which look like real values: `comments=0`, no milestone, no parent, `sub_issues=0`, no author and
no `created_at`. The route writes that record over the entry at
`src/devops_cli/server/routes/webhooks.py:292` and `:381`, and `update_item_from_webhook` writes the
same defaults into the item read model of `valkey-roadmap`
(`src/devops_cli/roadmap/stores/item_read_model.py:200-221`). `store.issue` returns a fresh entry
with no GitHub request (`src/devops_cli/roadmap/stores/github_store.py:1295-1297`), and `item`
applies the item rules, such as `roadmap.skip_authors`, to that record (**#11307**).

## What Changes

- The webhook route removes the cached issue entry of a delivery with `forget_issue` in place of
  writing a record built from `WebhookIssue`. The same rule holds for the delivery of a comment on
  an issue and for the delivery that the App bot sends as its own write.
- A delivery sends no GitHub request for the cache and counts no result of
  `devops_cli_brain_reads_total`. `devops_cli_brain_writes_total` counts only `removed`, when the
  process learns from a delivery that a repository with cached entries is private, as today. The next read of the issue is a
  cache miss, and a miss costs one issue read of GitHub.
- `update_item_from_webhook` unlinks the item hash of the payload issue in place of writing it, and
  writes no default value. The route calls it on the delivery path and on the App-bot path, which
  returns before `deliver`. The open set still follows the state of the payload: a closed issue and an
  issue that left the repository leave it, and an open issue is in it.
- Code deleted: `issue_from_event` of `src/devops_cli/roadmap/stores/brain_issues.py` and, in
  `src/devops_cli/roadmap/stores/item_read_model.py`, the webhook branch that builds an
  `IssueRecord` and the helper `_webhook_labels`. The route loses `_remember_delivery_issue`; one
  `_forget_delivery_issue` serves each delivery, and `_remember_own_delivery_issue` becomes
  `_forget_own_delivery_issue`.
- A consumer observes the change: a cached issue entry is gone after a delivery, where it held
  values before, and the item read model of the dashboard holds no row with default values. The
  change therefore carries spec deltas for `project-brain/shared-cache`, `roadmap-service-webhooks`
  and `roadmap-item-read-model`.
- Each call with `fresh=True` in `roadmap`, `commands` and `server` is reviewed. None of them
  exists only because of this fault: each stays, and a comment above each call gives its reason, as
  the issue asks. `design.md` lists the calls. That review changes no behavior, so it carries no
  requirement of its own.
- `docs/CLUSTER.md` step 25 and the docstrings of the modules and of the route say that a delivery
  removes the entry.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/shared-cache`: the requirement "A delivery that says that an issue left removes its
  entry" becomes "A delivery that carries an issue removes its cached entry" and covers each
  delivery that carries an issue number. The requirement "Webhook issue caching decodes job records"
  is removed with `issue_from_event`. The scenario of "The brain holds the issue that a row reads"
  that names a webhook as the writer of the entry names the store instead.
- `roadmap-service-webhooks`: the two requirements that state the cached write, "The roadmap
  consumer writes the cached issue before it creates a Workflow" and "Own-write issue deliveries
  refresh the cached issue and create no Workflow", are removed. Two requirements take their place:
  "The roadmap consumer removes the cached issue of a delivery" and "Own-write deliveries remove the
  cached issue and create no Workflow". The requirement "A delivery gives the visibility of its
  repository" now states that the removal follows the visibility rule and sends no GitHub request.
- `roadmap-item-read-model`: the requirement "Signed issues deliveries update the item hash" is
  removed, and "Signed issues deliveries remove the item hash" takes its place. No other
  requirement changes.

## Impact

- `src/devops_cli/server/routes/webhooks.py` (`_forget_delivery_issue`, `_forget_own_delivery_issue`,
  `_keep_delivery_issue`, `_own_write_refusal`, the docstring of `roadmap_consumer`).
- `src/devops_cli/roadmap/stores/brain_issues.py` (delete `issue_from_event`, its imports and the
  docstring of `forget_issue` and of the module).
- `src/devops_cli/roadmap/stores/item_read_model.py` (`update_item_from_webhook` and the deleted
  `_webhook_labels`).
- Tests: `tests/server/routes/test_webhooks_brain.py`, `tests/roadmap/stores/test_item_read_model.py`,
  `tests/roadmap/stores/test_roadmap_record_owner.py` and the docstring of
  `test_fresh_item_read_bypasses_fresh_cache_without_etag` of
  `tests/roadmap/stores/test_github_store_brain.py`.
- The 15 modules of `src/devops_cli/roadmap` that hold a call with `fresh=True`: one comment above
  each call, and no other change.
- Documents: `docs/CLUSTER.md` step 25 and the rule `ST4` of `docs/SERVICE_PATTERNS.md`.
- No new dependency, no new setting, no new message, no manifest and no cluster change. The cache
  takes public repositories only, and the visibility rule of `forget_issue` sends no entry command
  for an unknown repository, or for a private one unless the process sends the `sweep` ACL user.

## Feasibility

**Premise verdict:** holds

The tree at the branch point holds the defect as the issue states it. The probes ran in this
checkout (`openspec --version` 2.4.1, `uv run python` on the editable install):

- The reproduction of the issue: `issue_from_event("example/app", WebhookIssue(number=7, title="T",
  body="b", state="open"))` gives the record `{'author_login': None, 'author_association': None,
  'comments': 0, 'milestone': None, 'created_at': None, 'parent': None, 'sub_issues': 0}`.
  `WebhookIssue` holds `body`, `labels`, `number`, `pull_request`, `state`, `state_reason`,
  `title` and `updated_at` only (`src/devops_cli/models/webhooks.py:88-107`), and `IssueRecord`
  defaults the other fields as the issue says (`src/devops_cli/roadmap/stores/store.py:877-899`).
- The route writes that record over the entry: `_keep_delivery_issue`
  (`src/devops_cli/server/routes/webhooks.py:330-343`) calls `_remember_delivery_issue`, which calls
  `remember_issue(repo, issue_from_event(repo, payload.issue), private=private)`
  (`webhooks.py:283-292`), and `_remember_own_delivery_issue` writes the same record for an
  own-write delivery of the App bot (`webhooks.py:381`). Both run for an `issues` delivery and for
  the `issue` object of an `issue_comment` delivery, because `_keep_delivery_issue` reads
  `payload.issue` whatever the event is.
- `update_item_from_webhook` builds the same `IssueRecord` from `payload.issue` and writes
  `item_hash_fields(record)` into `roadmap:v1:item:<owner>/<name>:<n>`
  (`src/devops_cli/roadmap/stores/item_read_model.py:200-221`), whose fields include `milestone`,
  `created_at`, `parent`, `sub_issues`, `sub_issues_completed` and `blocked_by`
  (`item_read_model.py:75-101`).
- `git grep -c "fresh=True" src/devops_cli/roadmap src/devops_cli/commands src/devops_cli/server`
  counts 24 in `src/devops_cli/roadmap` and 0 in `commands` and `server`. The issue names 22; #11314
  and #11352 added one call each after it. `git blame` on each of the 24 lines gives a commit whose
  subject names another issue, and no commit that introduced the webhook cache; `design.md` lists the
  24 with the reason of each.
- The reader of the item read model skips a number whose hash holds no field
  (`src/devops_cli/server/roadmap_reader.py:359`), and `get_item` answers None for an empty hash
  (`roadmap_reader.py:365-372`). `list_repos` counts the open set with `SCARD`
  (`roadmap_reader.py:338`).
- `forget_issue` (`src/devops_cli/roadmap/stores/brain_issues.py:408-422`) sends the removal through
  `_issue_cache` (`brain_issues.py:158-171`) and `TieredMapping.__delitem__`, which sends one
  `UNLINK` of the key (`src/devops_cli/valkey/tiered.py:172-178`), counts no result and sends no
  GitHub request. The route already imports it for a delivery of an issue that left the repository
  (`webhooks.py:295-306`).

## Existing Tool Considered

The alternatives check of the item gives the verdict `none`: the searches found webhook testing
sites and design articles, and no open, maintained tool that covers this need, because the fix
edits the cache-write code of this repository. The change edits that code instead. Written cost:
about 200 tokens to write, about 20k tokens to keep and fix until it matches a tool over the first
year, and about 1 hour of elapsed time. Internal code deleted: `issue_from_event`
(`src/devops_cli/roadmap/stores/brain_issues.py:425-448`), the webhook record branch of
`update_item_from_webhook` with `_webhook_labels`
(`src/devops_cli/roadmap/stores/item_read_model.py:156-221`) and `_remember_delivery_issue`
(`src/devops_cli/server/routes/webhooks.py:283-292`).
