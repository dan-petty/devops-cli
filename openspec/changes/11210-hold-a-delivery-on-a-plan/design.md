# Design: #11210

## Context

See `proposal.md` for the defect. The current code constrains the approach:

- `_hold_pre_merge` takes `is_plan: bool` and returns before any GitHub read when it is true (`src/devops_cli/roadmap/watch_row.py:1201-1223`). The early return is the only place that decides whether a pull request is a plan for the pre-merge hold.
- In the GraphQL path, `is_plan` is true when `_find_plan_item` matches the recorded plan number and head branch of an open item (`src/devops_cli/roadmap/watch_row.py:425-441,1270-1285`). The REST path resolves the same record (`src/devops_cli/roadmap/watch_row.py:1345-1356`). `recorded_plan` does not clear when `implement` uses the plan branch for the delivery (`docs/ROADMAP_WORKFLOW.md:399`).
- The readiness gate `_judge_pre_merge` returns early only when `plan_issue(title)` is not None (`src/devops_cli/github/merge_readiness.py:698-717`). `plan_issue` matches the plan title prefix (`src/devops_cli/roadmap/grounding.py:358-370`).
- The title is already present in both watch-row reads: the GraphQL query selects `title` (`src/devops_cli/roadmap/watch_row.py:190-208`), and `PullStatus` has `title: str = ""` (`src/devops_cli/github/client.py:156-195`). `_process_graphql_nodes` does not extract it today, and `_evaluate_pull` has no title parameter (`src/devops_cli/roadmap/watch_row.py:536-550,1265-1318,1418-1445`).
- The existing watch-row plan test uses a GraphQL node with the helper default title `feat: test` (`tests/roadmap/test_roadmap_watch_row.py:101,2878-2914`) because the old hold ignored the title.

## Goals / Non-Goals

**Goals:**

- The watch row holds a delivery pull request on the recorded plan branch when a pre-merge step is unfinished, and leaves a plan pull request with no hold.
- Both the watch row and the readiness gate use one title rule for a plan pull request.
- Both GraphQL and REST paths pass the pull request title into the pre-merge hold.

**Non-Goals:**

- Change what counts as an unfinished pre-merge step (`src/devops_cli/roadmap/pre_merge.py`).
- Change how `is_plan` routes the other watch-row rules such as review, ready marks, conflict checks or status sync.
- Change the readiness gate, its title regex, or the plan title written by the stage job.

## Decisions

### D1. Pass the title into the pre-merge hold and test it with `plan_issue`

Add `title: str` to `_evaluate_pull` and extract `title = str(node.get("title") or "")` in `_process_graphql_nodes`; in `_process_rest_pulls` pass `pull_status.title`. Pass the title from `_evaluate_pull` to `_hold_pre_merge`, remove its `is_plan` parameter and early return, and return early when `plan_issue(title) is not None`. Import `plan_issue` from `devops_cli.roadmap.grounding`; that module imports neither `watch_row` nor a module that imports it (`src/devops_cli/roadmap/grounding.py:13-35`). Update the `_hold_pre_merge` docstring to state the title rule.

- Chosen: `plan_issue` is the exact function that `_judge_pre_merge` calls (`src/devops_cli/github/merge_readiness.py:716`), so both gates cannot drift on the title form.
- Rejected: keep the `is_plan` early return. The record stays true for a delivery on the plan branch, which is the reported defect (`src/devops_cli/roadmap/watch_row.py:1221`).
- Rejected: use only the recorded plan number and branch. Both the plan and the delivery have that record (`docs/ROADMAP_WORKFLOW.md:399`), so it cannot tell them apart.
- Rejected: read the title again inside `_hold_pre_merge` over REST. Both input paths already carry it, so a second GitHub request is unnecessary and adds a failure mode.

### D2. Keep `is_plan` for the other watch-row rules

The item record still tells the row which item a plan pull request belongs to and which path a plan draft takes. Only the pre-merge hold changes its decision to the title. Other uses of `is_plan` stay (`src/devops_cli/roadmap/watch_row.py:569,572,598,627,1079,1168,1179`).

- Chosen: the issue asks for the two pre-merge gates to agree; a broader change to plan detection is not needed and would alter review, ready, conflict and status behavior.
- Rejected: derive `is_plan` itself from the title in `_process_graphql_nodes` and `_resolve_rest_item`. The record-based value is also used to find the item of a plan pull request (`_find_plan_item`), and replacing it would change unrelated paths.

### D3. Prove both gates and both watch-row paths offline

Add tests in `tests/roadmap/test_roadmap_watch_row.py` with the existing `InMemoryRoadmapStore`, `GitHubApiFake`, `_route_graphql`, `_green_delivery`, `route_compare_files` and `route_file` helpers:

- A delivery title on an item whose record names the pull request and branch as its plan (`StageRecordKey.PR` and `StageRecordKey.BRANCH`), with `auto_merge=True` and `_PRE_MERGE_TASKS`: assert `result.held_pre_merge == (pull,)`, one `disablePullRequestAutoMerge` with `{"id": f"PR_{pull}"}`, one comment that names `Run the live move`, and no merge call.
- The plan title `docs(spec): plan #<issue> <summary>` on the same recorded plan, with `auto_merge=True` and `_PRE_MERGE_TASKS`: assert no comment and no auto-merge mutation. Update `test_the_row_holds_nothing_for_the_plan_pull_request_of_an_item` to give its GraphQL node that plan title (`tests/roadmap/test_roadmap_watch_row.py:2878-2914`).
- A delivery without a plan record, with `auto_merge=True` and an unfinished step: assert it is held as before.
- REST fallback under a GraphQL quota hold for a delivery title on a recorded plan with `auto_merge=True` and an unfinished step: route `GET /repos/{REPO}/pulls/{pull}` with `"title": "feat: delivery PR"`, `"auto_merge": {"mergeMethod": "SQUASH"}`, `"node_id": f"PR_{pull}"`, check runs, compare files and the tasks file; assert the same hold, mutation and one comment.
- REST fallback under a GraphQL quota hold for the plan title `docs(spec): plan #<issue> <summary>` on the same recorded plan, with `auto_merge=True` and `_PRE_MERGE_TASKS`: route the same reads as the delivery REST test; assert no comment and no auto-merge mutation. An empty or omitted title also causes a hold, so only this plan-title REST test catches an omitted `pull_status.title`.
- A test that calls `_judge_pre_merge` (`src/devops_cli/github/merge_readiness.py:698`) and runs the watch row with the same pull request title and item record for a delivery title and a plan title; assert both hold the delivery and neither holds the plan. `_judge_pre_merge` takes a `_Verdict`, a `pr_data` dict with `title` and `head.sha`, a complete `ChangedFilesRead`, the GitHub session and `applies=True`; the fake route answers the tasks read.

- Chosen: the end-to-end watch-round tests prove the Service behavior and mutation, and the direct gate test pins the agreement from the issue.
- Rejected: test only `plan_issue`. That would not show that the watch row passes the title or turns off auto-merge.
- Rejected: rely on the existing plan test unchanged. Its node default title is `feat: test` (`tests/roadmap/test_roadmap_watch_row.py:101`), so after the fix that fixture describes a delivery title and correctly becomes held; the fixture must use the plan title it intends.

### D4. State the title rule in the workflow document

Update the pre-merge paragraph at `docs/ROADMAP_WORKFLOW.md:311` to state that both `devops pr check-readiness` and the watch row identify a plan pull request by its title (`docs(spec): plan #<issue> <summary>`), so a delivery on the plan branch is held while a plan is not.

- Chosen: the paragraph describes both gates together and currently does not state how a plan pull request is exempt.
- Rejected: leave the document unchanged. The watch row now follows a rule that the paragraph should name for a reader.

## Risks / Trade-offs

- A plan pull request with a title that does not match the plan prefix is now held when its change has an unfinished pre-merge step, just as the readiness gate already holds it. This is the intended agreement; the stage job writes the prefix (`src/devops_cli/roadmap/grounding.py:358-362`).
- Plan pull requests in existing tests whose GraphQL fixture uses the default `feat: test` title now read the changed files for the hold. Their assertions cover mutations and comments; any fixture that asserts exact request counts will need the plan title. The test task updates the known plan-title fixture.
- The REST path now uses `PullStatus.title`. An omitted title gives a hold, so the REST fallback tests prove the title path with the pair: the delivery title test asserts a hold and the plan title test asserts no hold.

## Open Questions

None.
