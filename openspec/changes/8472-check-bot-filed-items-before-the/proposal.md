# Proposal: #8472

## Why

The alternatives row never checks an item that a bot opened, unless refine's review approved that item before (#8472).
Refine approves a bot item only when the item is Ready, and an item is Ready only with a recorded alternatives check.
So no bot-filed item reaches Ready: each one stays New with the step `alternatives`.
The triage data of 2026-12-04 held 97 such items with no judge verdict. A live count of 2026-12-05 gives 74 items of bots (73 of the Service App, 1 of `github-actions`) and 3 of a person. #8090, the item that blocks a P0 item, is one of them.

## What Changes

- `_is_eligible` in `src/devops_cli/roadmap/alternatives.py:868` keeps `is_trusted(item)` and drops `is_approved(item)`, and the import of `is_approved` at line 226 goes.
  The row takes an open New or Ready item of the Service App or of `github-actions[bot]` with no judge verdict, and it still leaves out an item of another bot or of an outside account.
- Refine and the approval do not change.
  Refine sets a bot item Ready only after its review approved it (`src/devops_cli/roadmap/refine/refine.py:4758`), and `is_approved` (`src/devops_cli/roadmap/trust.py:81`) still gates the stage job (`src/devops_cli/roadmap/stage/stage.py:516`) and the implement job (`src/devops_cli/roadmap/implement/implement.py:350`).
  The check writes a verdict in the job record and sets no Status (`git grep -n "ItemField.STATUS" -- src/devops_cli/roadmap/alternatives.py` prints no line), so it can run before the review.
- The two tests of the alternatives reader in `tests/roadmap/test_roadmap_trust.py` state the new rule: an App item with no judge verdict is checked, and an item of another bot and of an outside account is not.
  The test that asserts an edited body leaves an approved bot item out goes, because the selection reads no approval.
- `docs/roadmap/alternatives.md:181`, `docs/roadmap/refine.md:64` and `docs/ROADMAP_WORKFLOW.md:153` state the new rule in this pull request.
  The issue names line 130 of `docs/ROADMAP_WORKFLOW.md`; the sentence is at line 153 now.
- The Purpose of `openspec/specs/roadmap-author-trust/spec.md` stops saying that the trust check of every job holds the approval, because `openspec archive` keeps the Purpose of a spec that has one.
- A bot item whose review refused it is checked again after `roadmap.alternatives.recheck_days` like an item of a person.
  The check records a verdict and no approval, so the second check is what makes its alternatives gate current again.

This change carries a spec delta because the selection of a `devops` command and of a Service row is behavior that a consumer observes.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-alternatives/selection`: the requirement "The check takes the items that need one, in order" takes a trusted item of a bot with no approval, and its scenarios of an item of a bot change.
- `roadmap-author-trust`: the requirements "An item of a bot needs the approval of refine's review" and "A job trusts an author with write access or a bot with an exact login" keep the approval for the stage and implement jobs only.

## Impact

- `src/devops_cli/roadmap/alternatives.py`: one condition and one import name go. No other module reads `_is_eligible`.
- `tests/roadmap/test_roadmap_trust.py`: the test at line 341 goes and a new test states the rule, and the test at line 355 changes. `tests/support/roadmap_trust.py` holds the approval helper and does not change.
- `docs/roadmap/alternatives.md`, `docs/roadmap/refine.md`, `docs/ROADMAP_WORKFLOW.md` and the Purpose of `openspec/specs/roadmap-author-trust/spec.md`.
- No setting, record key, manifest, dependency or model prompt changes.
- The first pass after the release checks about 75 items (the live count of 2026-12-05). `roadmap.alternatives.first_pass_limit` is 20 by default and the row runs about six times a day, so the pass takes about a day (`docs/roadmap/alternatives.md:183`).
- Until the release reaches the cluster, `devops roadmap alternatives --item 8090 --confirm` checks #8090 and unblocks the P0 item that it holds (`docs/commands/roadmap.md:87`).

## Feasibility

- `git grep -n "is_approved" -- src/devops_cli/roadmap/alternatives.py` prints 2 lines: the import at `src/devops_cli/roadmap/alternatives.py:226` and the condition at `src/devops_cli/roadmap/alternatives.py:873`. So the change edits one predicate and one import.
- `src/devops_cli/roadmap/alternatives.py:868-874` `_is_eligible` holds `item.state is GitHubState.OPEN and item.status in {NEW, READY} and is_trusted(item) and is_approved(item)`, and `select_items` filters the store with it at line 917.
- `src/devops_cli/roadmap/trust.py:81-88` `is_approved` gives `True` for an item of a person, and for a bot item `approved and is_unchanged(item, item.body)`, where `approved` is `refine.judge` `approved`.
- `src/devops_cli/roadmap/refine/refine.py:4758` runs the judge only `if is_ready and is_bot_filed(item)`, and `is_ready` needs `alternatives_gate` (`src/devops_cli/roadmap/refine/refine.py:2200`, read at line 4753). The cycle of the issue holds on this branch.
- `uv run pytest -n 4 tests/roadmap/test_roadmap_trust.py` passes 33 tests before the change.
- `git grep -n "select_items" -- tests/roadmap/test_roadmap_trust.py` prints 3 lines: the import at line 25 and the calls at lines 348 and 364, in the test functions that start at lines 341 and 355. The issue names the same two tests.
- `git grep -l "select_items" -- tests/` lists 8 files. `git grep -n "\[bot\]"` of the other 7 finds only an item of `dependabot[bot]` and of `another-tool[bot]`, which the trust rule leaves out either way, so `tests/roadmap/test_roadmap_trust.py` is the only test file whose `select_items` test seeds an item of a trusted bot.
- `git grep -n` of the three sentences gives `docs/ROADMAP_WORKFLOW.md:153`, `docs/roadmap/alternatives.md:181` and `docs/roadmap/refine.md:64`, and no other document holds them.
- The count of 97 bot items is stale: the live count of 2026-12-05 is 74 (task 1.1 repeats it). The read-only snapshot `/run/roadmap/work/github/issue-index.jsonl` holds 381 issues with each body cut at 500 characters, and a cut body holds no job record, so the snapshot cannot count the items at `refine.next_step` `alternatives`. The census is the first task.
- Not confirmed: the live state of #8090 and of the other bot items, the release that carries the change, and the effect of the first pass on the cluster.

## Existing Tool Considered

The alternatives check of 2026-12-05, in the block of the issue body, gave the verdict `none` with no tool, and its three searches found no open tool or library that gates a bot-filed roadmap item on an alternatives check.
The need is one predicate in this project's own selection code, so no tool covers it and the change adds no dependency.
The written cost is about 15 lines of code, 2 tests and 3 doc lines: about 30 minutes of agent time and about 15k tokens to build, keep and fix that code.
The change deletes one condition and one import name of `src/devops_cli/roadmap/alternatives.py`, and it deletes one test of the old rule.
