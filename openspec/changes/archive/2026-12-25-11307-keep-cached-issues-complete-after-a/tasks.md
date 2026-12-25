## 1. Behavior: a delivery removes the cached issue entry

- [x] 1.1 Add the regression test to `tests/server/routes/test_webhooks_brain.py`, and change the tests of
  the file that assert a webhook-written entry. `_deliver` (`:402`) and `_Service`/`_app`
  (`:58-100`) already drive a signed delivery with a fake tier. The fixture `github_api` is the fake GitHub client, and
  `remember_issue(..., private=False)` seeds an entry with each field.
  - Add `test_an_issue_delivery_with_a_newer_updated_at_removes_a_complete_entry`: seed a
    `CachedIssue` of issue 42 of `REPO` whose `IssueRecord` holds `comments=3`, `milestone="v1"`,
    `parent=8`, `sub_issues=2`, `created_at=datetime(2026, 11, 20, tzinfo=UTC)`,
    `author_login="alice"` and `author_association="OWNER"`, then send the signed `issues` `labeled`
    delivery of `_deliver` with `updated_at` at `2026-11-23T22:18:00Z`. Assert
    `cached_issue(REPO, 42, private=False) is None`, and that the fake GitHub client records no
    request. This test fails on the tree before task 1.2: the route writes a record whose `comments`
    is 0, `milestone` and `parent` are None and `author_login` is None.
  - Change `test_a_labeled_issue_event_writes_the_entry_before_the_wake` (`:103`) into
    `test_a_labeled_issue_event_removes_the_entry_before_the_wake`: seed a complete entry first, keep
    the assertion on the entry that the monkeypatched `submit_sweep_workflow` reads, and assert it is
    None. It fails on the tree before task 1.2.
  - Delete `test_an_issue_event_with_int_repair_rounds_decodes_the_job_record` (`:165`) and
    `test_a_comment_event_with_int_repair_rounds_and_malformed_field_decodes_cleanly` (`:205`): no
    delivery builds a record now. Add `test_a_comment_delivery_removes_the_entry_of_its_issue`, which
    seeds an entry of issue 44, delivers the `issue_comment` `created` payload of `:205` from a
    `COLLABORATOR`, and asserts the entry is gone and no validation error reaches the route.
  - Change `test_newer_own_write_issue_webhook_updates_cache_and_creates_no_workflow` (`:249`) into
    `test_an_own_write_issue_webhook_removes_the_cache_entry`: keep the seeded entry and the payload,
    and assert the entry is None. Change `test_stale_or_comment_own_write_webhook_keeps_newer_cache_entry`
    (`:313`) into `test_an_own_write_comment_webhook_removes_the_cache_entry`: seed an entry, deliver
    an App-bot `issue_comment` payload for that issue, and assert the entry is None and no Workflow
    exists. In `test_a_delivery_of_an_issue_that_left_removes_its_entry_and_creates_a_sweep` and
    `test_a_delivery_of_the_app_for_an_issue_that_left_writes_no_entry`, seed the entry with
    `remember_issue`: a `labeled` delivery seeds it today, and writes nothing after task 1.2. Add
    `test_an_own_write_pull_request_webhook_keeps_the_issue_entry`: seed an entry, deliver
    an App-bot `pull_request` payload with no issue, and assert the entry stays.
  - Change the three visibility tests (`:440`, `:468`, `:482`) to seed the entry and assert the
    removal: with no ACL user and `private: true` the fake holds no key and no
    `devops_cli_brain_writes_total{store="issue"}` sample with the result `private` or `unknown`
    rises; under the `sweep` user the key of the seeded entry is gone after the delivery; a delivery
    with no `private` removes nothing while the process holds no visibility answer, and removes the
    seeded entry after `visibility_of(REPO, lambda: False)`.
  Verification: `$ uv run pytest -n 4 tests/server/routes/test_webhooks_brain.py`
- [x] 1.2 Implement the route in `src/devops_cli/server/routes/webhooks.py`. Replace
  `_remember_delivery_issue` (`:283`) and `_forget_delivery_issue` (`:295`) with one
  `_forget_delivery_issue(repo, payload)` that removes the entry of `payload.issue.number` with
  `forget_issue` and `private = payload.repository.private if payload.repository is not None else
  None`. In `_keep_delivery_issue` (`:330`), call `update_item_from_webhook` and then
  `_forget_delivery_issue` for each delivery, with no `issue_left` branch, and keep
  `_remember_delivery_pull_request`. Change `_remember_own_delivery_issue` (`:346`) into
  `_forget_own_delivery_issue`: when `payload.issue` holds a number, it calls
  `update_item_from_webhook(repo, "issues", payload.action, payload)` when the payload carries no
  comment, and it removes the cached issue entry with `forget_issue` with no comparison of
  `updated_at` and no early return for a comment. It keeps no import of `cached_issue`,
  `issue_from_event` or `remember_issue`. Update the docstrings of the three helpers and
  of `_remember_delivery_pull_request` (`:306`), which names a deleted function,
  of `_own_write_refusal` (`:384`) and of `roadmap_consumer` (`:423-433`): a delivery that carries an
  issue removes its entry. In `src/devops_cli/roadmap/stores/brain_issues.py`, delete
  `issue_from_event` (`:425-448`) and the imports that only it used, and update the module docstring
  and the docstring of `forget_issue` (`:408-420`) to say that a webhook delivery of an issue of the
  repository removes the entry. Update the module docstring of `test_webhooks_brain.py` too. Run `uv run ruff check --fix` on both files for the import order.
  Verification: `$ uv run pytest -n 4 tests/server/routes/test_webhooks_brain.py tests/roadmap/stores/test_brain_issues.py && uv run mypy src/devops_cli/server/routes/webhooks.py src/devops_cli/roadmap/stores/brain_issues.py`
- [x] 1.3 Delete the reader that used `issue_from_event`: remove the import at
  `tests/roadmap/stores/test_roadmap_record_owner.py:20`, the helper `_event` (`:134-138`) and its
  entry in the `READERS` parametrization (`:150`). In
  `tests/roadmap/stores/test_github_store_brain.py:428`, change the docstring of
  `test_fresh_item_read_bypasses_fresh_cache_without_etag` from "even when a webhook wrote an entry
  with no ETag" to "even when the stored entry holds no ETag".
  Verification: `$ uv run pytest -n 4 tests/roadmap/stores/test_roadmap_record_owner.py tests/roadmap/stores/test_github_store_brain.py && ! git grep -n "issue_from_event" src/ tests/`

## 2. Behavior: the item read model removes the item hash of a delivery

- [x] 2.1 Change the webhook test of `tests/roadmap/stores/test_item_read_model.py`
  (`test_webhook_labeled_delivery_updates_item_hash_and_refreshes_ttl_with_no_github_request`,
  `:217`) into `test_a_webhook_delivery_removes_the_item_hash`. Write a complete record with
  `write_listing_read_model`, whose `_sample_record` (`:63`) gains `milestone="v1"`, `parent=8`,
  `sub_issues=2`, `sub_issues_completed=1` and a `created_at`, and drive the delivery with
  `_keep_delivery_issue`. Assert that the item hash holds no field, that the number stays in the open
  set, and that no field holds the milestone, the parent or the creation time. Keep the `unlabeled`
  and `deleted` cases: `deleted` still takes the number out of the open set. Add five cases: a
  `closed` delivery, whose payload state is `closed`, takes the number out of the open set, and an
  `opened` delivery of a new issue puts its number into the open set, as today; a
  listing round after a delivery writes the hash again with a TTL above 0; a delivery whose issue
  carries a pull request marker keeps each key; and an App-bot `issues` `labeled` delivery through
  `_forget_own_delivery_issue` removes the hash and keeps the number in the open set. This test
  fails on the tree before task 2.2: the hash holds the record of the payload, with an empty
  milestone and an empty parent.
  Verification: `$ uv run pytest -n 4 tests/roadmap/stores/test_item_read_model.py`
- [x] 2.2 Implement the removal in `src/devops_cli/roadmap/stores/item_read_model.py`. In
  `update_item_from_webhook` (`:169`), build `commands = [["UNLINK", key]]`, and add
  `["SREM", set_key, str(issue.number)]` when `issue_left(event, action)` holds (`:195`) or
  `issue.state` is `closed`, else `["SADD", set_key, str(issue.number)]`. The payload carries the
  state, so the open set follows it as today. Delete the
  branch that builds the `IssueRecord` (`:200-221`), the helper `_webhook_labels` (`:156-166`) and
  the imports that only they use (`split_record`, `decode_job_record`, `written_elsewhere`,
  `GitHubState` if it is then unused). Update the module docstring, the comment above
  `ITEM_READ_MODEL_TTL_SECONDS` (`:40`) and the docstring of `update_item_from_webhook`: a delivery
  removes the hash, the open set follows the state of the payload, and a listing round writes the hash
  again.
  Verification: `$ uv run pytest -n 4 tests/roadmap/stores/test_item_read_model.py tests/server/test_roadmap_api.py && uv run ruff check src/devops_cli/roadmap/stores/item_read_model.py && uv run mypy src/devops_cli/roadmap/stores/item_read_model.py`

## 3. Review: the calls with `fresh=True` keep only other reasons

- [x] 3.1 State the reason of each call with `fresh=True` in a comment. Run
  `git grep -n "fresh=True" src/devops_cli/roadmap src/devops_cli/commands src/devops_cli/server` and
  compare each line with the table of `design.md`. The table names the function of each call; the line
  numbers move with each merge. For each call, read its function, and write one comment line directly
  above the statement that holds the call: `# Fresh read: <reason>`, with the reason of the table in at
  most 100 characters. A call that is not in the table gets a comment and a new row. Remove a call only
  when no reason other than the record that a delivery wrote is left, and write that in `design.md`.
  Verification: `$ test "$(git grep -h '# Fresh read:' src/devops_cli/roadmap src/devops_cli/commands src/devops_cli/server | wc -l)" -eq "$(git grep -h 'fresh=True' src/devops_cli/roadmap src/devops_cli/commands src/devops_cli/server | wc -l)" && uv run ruff check src/devops_cli/roadmap && uv run ruff format --check src/devops_cli/roadmap`

## 4. Documents: a delivery removes the entry

- [x] 4.1 Correct step 25 of `docs/CLUSTER.md`, which holds the sentence "The roadmap consumer writes
  the issue from incoming webhook payloads into the cache before it creates a unit or a sweep", the
  sentence about the own-write refresh, and the sentence that names `fresh=True` callers. Write that
  the consumer removes the cached issue entry of each delivery that carries an issue, that the
  delivery sends no GitHub request, that the next read is a miss with one issue read, and that a
  caller passes `fresh=True` for a read that another writer can make old: before a write to the item or
  its record, for the result of a Job that another process ran, and to check a Status write. Write it in
  ASD-STE100. In the rule `ST4` of `docs/SERVICE_PATTERNS.md:89`, write that a webhook event removes the
  cached issue and refreshes the cached pull request in the project brain, and that a job reads that
  cache before it reads GitHub.
  Verification: `$ uv run devops docs check && uv run vale docs/CLUSTER.md docs/SERVICE_PATTERNS.md`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11307-keep-cached-issues-complete-after-a`.
- Pending an agent: run `uv run pytest -n 4 tests/server/routes/test_webhooks_brain.py tests/roadmap/stores/test_item_read_model.py` on `origin/main` after the merge and post one comment on the item with the result of both files, the count of passed tests and the names of the tests that failed on the base.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
