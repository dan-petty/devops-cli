# Tasks

## 1. The start digest holds only a pending proposal whose op carries text

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_durable.py`, `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_visibility.py`, `tests/commands/test_brain_commands.py`, `tests/roadmap/test_brain_durable.py`. Changes: `src/devops_cli/roadmap/brain_durable.py`, `tests/commands/test_brain_commands.py`, `tests/roadmap/test_brain_durable.py`.

- [x] 1.1 In `tests/commands/test_brain_commands.py`, give the record of `_seed_pending` (lines 628-644) the field `"op": "add"`, which is the op that a written note has (`src/devops_cli/roadmap/brain_store.py:725`), so the existing case `test_a_digest_holds_the_own_pending_entries_of_other_harnesses` (line 800) seeds a record of the form that the store writes. Add `test_a_digest_holds_no_pending_feedback_proposal`, parametrized over the ops `confirm`, `stale`, `wrong` and `tombstone`: it seeds the entry `e1` with `_seed` and one pending proposal `p1` of `ws-1` with `_seed_pending(roadmap_state_valkey, "p1", op=op, kind="", title="", body="")`, runs `_digest("kilo")`, and asserts that `[line.split()[1] for line in payload["lines"]] == ["entry:e1"]`. Add `test_a_digest_holds_a_pending_add_and_a_pending_update`: it seeds `p1` with `op="add"` and `p2` with `op="update", kind=""`, title `"Update of i-p2"` and body `"more on p2"`, runs `_digest("kilo")`, and asserts that the two `proposal:` ids are in the lines and that the line of `p1` holds `"pending p1"` and `"body of p1"` and the line of `p2` holds `"Update of i-p2"` and `"more on p2"`. Add `test_show_reads_a_pending_feedback_proposal_of_its_own_client`: it seeds `p1` with `op="stale", kind="", title="", body=""`, runs `_run("show", "proposal:p1", "--json")`, and asserts exit code 0 and `payload["state"] == "pending"`. Watch the two digest cases fail before the code change.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_brain_commands.py -k "digest or pending_feedback"`
- [x] 1.2 In `tests/roadmap/test_brain_durable.py`, add `test_a_digest_holds_no_pending_feedback_proposal`: it writes one entry `a` with `_put`, one pending proposal `p1` of `ws-1` with `_pending(client, REPO, "p1", "ws-1", op="add")` and one pending proposal `p2` of `ws-1` with `_pending(client, REPO, "p2", "ws-1", op="stale", kind="", title="", body="")`, each with `provenance={"client": "ws-1", "harness": "claude-code"}`, which the start-digest rule of `src/devops_cli/roadmap/brain_visibility.py:92-102` requires; the helper `_pending` (lines 319-334) writes no provenance today. It resets the cache with `brain_durable.reset_entries_cache()`, reads `brain_durable.digest_lines(_reader(harness="kilo"), 8_000, client=client)`, and asserts that the ids of the lines are `["entry:a", "proposal:p1"]`: both records are of the kind `insight` and hold no sort time, so the entries come before the pending records (`src/devops_cli/roadmap/brain_durable.py:485-492`). On the base the lines also hold `proposal:p2`; watch the case fail before the code change.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_durable.py -k digest`
- [x] 1.3 In `src/devops_cli/roadmap/brain_durable.py`, import `CONTENT_OPS` from `devops_cli.roadmap.brain_store` (the import block at lines 35-43) and add the pending record of a readable scope in `digest_lines` (lines 488-490) only when `record.get("op") in CONTENT_OPS and rule.admits(record)`. Extend the docstring of `digest_lines` (lines 469-473) with the rule: the digest holds a pending proposal only when its op is `add` or `update`, and a pending feedback proposal gives no line. Change nothing in `_pending_records`, `_pending` or `read_entry`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_brain_commands.py tests/roadmap/test_brain_durable.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/brain_durable.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/brain_durable.py tests/commands/test_brain_commands.py tests/roadmap/test_brain_durable.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_service.py -k digest`

## 2. Integration checks

Kind: other. Reads: the changed files. Changes: none.

- [x] 2.1 Run the targeted tests, the type check of the changed module, the repository lint target and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_brain_commands.py tests/roadmap/test_brain_durable.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/brain_durable.py`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 11756-pending-feedback-gives-empty-lines-in --strict`

## Workflow follow-up

- Archive the change as the last commit of the pull request, after every task is ticked and the checks pass: `uv run devops openspec archive 11756-pending-feedback-gives-empty-lines-in`.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/commands/test_brain_commands.py -k digest` on `origin/main` and post its result in one comment on #11756: the digest cases of the command pass and each pending-feedback digest case gives the entry that was written beside it and no `proposal:` line.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
