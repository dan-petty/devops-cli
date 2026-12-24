# Tasks

## 1. Decide the hold of the watch row by the pull request title

Kind: behavior. Reads: `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/roadmap/grounding.py`, `src/devops_cli/github/merge_readiness.py`, `tests/roadmap/test_roadmap_watch_row.py`. Changes: `src/devops_cli/roadmap/watch_row.py`, `tests/roadmap/test_roadmap_watch_row.py`.

- [x] 1.1 Write failing tests in `tests/roadmap/test_roadmap_watch_row.py`: a delivery-title pull request on an item whose record names it and its branch as `stage.pr` and `stage.branch`, with auto-merge armed and `_PRE_MERGE_TASKS`, asserts one auto-merge disable, one comment naming `Run the live move` and no merge call; a plan-title pull request (`docs(spec): plan #<issue> <summary>`) on the same record, with auto-merge armed and `_PRE_MERGE_TASKS`, asserts no comment and no mutation; a delivery without a plan record is held; a REST-fallback delivery title on a recorded plan with an armed auto-merge and an unfinished step is held; a REST-fallback plan title on the same record with an armed auto-merge and an unfinished step is not held, which proves the REST path passes the title because an omitted title also holds; and a test calls the watch-row hold path and `_judge_pre_merge` with the same title and item record for a delivery title and a plan title and asserts both hold the delivery and neither holds the plan. Give the GraphQL node in `test_the_row_holds_nothing_for_the_plan_pull_request_of_an_item` its plan title instead of the helper default.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_watch_row.py`
- [x] 1.2 In `src/devops_cli/roadmap/watch_row.py`, import `plan_issue` from `devops_cli.roadmap.grounding`, pass `title` into `_evaluate_pull` from the GraphQL node title (`str(node.get("title") or "")`) and from `pull_status.title` on the REST path, pass it to `_hold_pre_merge`, remove the `is_plan` parameter and early return of `_hold_pre_merge`, and return when `plan_issue(title) is not None`. Keep `is_plan` for the other watch-row rules and update the `_hold_pre_merge` docstring to state the title rule.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_watch_row.py tests/roadmap/test_roadmap_pre_merge.py tests/github/test_merge_readiness.py`

## 2. Documents

Kind: documents. Reads: `docs/ROADMAP_WORKFLOW.md`. Changes: `docs/ROADMAP_WORKFLOW.md`.

- [x] 2.1 In `docs/ROADMAP_WORKFLOW.md` at the pre-merge paragraph (line 311), state that both `devops pr check-readiness` and the row `watch` identify a plan pull request by its title `docs(spec): plan #<issue> <summary>`, so a delivery on the plan branch is held while a plan is not.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Validate the change artifacts with strict OpenSpec validation.
  - Verification: `$ uv run devops openspec validate 11210-hold-a-delivery-on-a-plan --strict`

## Workflow follow-up

- Pending an agent: after the release, run `uv run pytest -n 4 tests/roadmap/test_roadmap_watch_row.py -k "plan_pull_request or recorded_plan or gates_agree"` on the release commit and post one comment on #11210 with the passed test count, confirming that a delivery title on a recorded plan pull request is held and a plan title is not.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
