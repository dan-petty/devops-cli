# Design

## Decisions

1. **Reuse `item_comments` in `StageGitHub.read_issue`.** Convert trusted `CommentView` entries into `HeldComment` via `held_comments` so `read_issue(number)` uses `fit_comments` with a section form (`IssueCommentForm` or parameterized `SectionForm`) whose notice points at `read_issue(number=..., comment=...)`. Add optional `comment: int = 0, start_line: int = 1` arguments on `StageGitHub.read_issue` and `StageTools.read_issue`, backed by `CommentReader` with a configurable next-page call template so pagination logic stays in one helper.
2. **Keep `get_last_comments` on `GitHubClient` and add `get_issue_comments`.** Existing client unit tests verify `get_last_comments` (`tests/github/test_github_client_issue_reads.py`); adding `get_issue_comments` paginates from page 1 (`total == 0` sends zero comment requests) and lets `read_issue` and `stage_github_snapshot` read all trusted comments without count or length caps.
3. **Pass `comments_on` from `fix_plan._attempt` into `revise_plan`.** Reading `raw_comments = store.comments_on(number)` once lets `fix_plan` build `plan_source` and pass `comments_on=lambda _n: raw_comments` to `revise_plan`, enabling `RequestForm` comments and `read_comment` for both planner and reviewer.
4. **Carry `StepComments` across the `fix-checks` phase split via `AgentInput`.** `judge_round` reads `store.comments_on(item_num)` only when returning an active confirmed `FixRound`; `prepare_round` computes `plan_at` when `not is_plan` and writes `StepComments` into `AgentInput.comments`; `agent_phase` reconstructs `StepComments` onto `_OneItem`, and `model_fix` forwards it to `run_fix_step(..., comments=...)` without changing the single-argument `Repair.model` protocol.

## Rejected alternatives

- Raising `CONST_ROADMAP_STAGE_ISSUE_COMMENTS` or `CONST_ROADMAP_STAGE_ISSUE_COMMENT_CHARS`: a fixed count or character cap still drops or cuts older decisions.
- Extending `read_comment` with an issue number for other issues: `read_comment` stays scoped to the current item, while `read_issue(number, comment, start_line)` keeps other-issue reads under one tool.
- Calling `store.comments_on` directly inside `model_fix`: the `agent` phase in `fix_checks_phases` runs without GitHub credentials, so `prepare` must read and pass `StepComments` in `work/input.json`.
