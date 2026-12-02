# Proposal: #6189

## Why

The stage tool `read_issue` still cuts each comment of another issue to 600 characters (`CONST_ROADMAP_STAGE_ISSUE_COMMENT_CHARS`) and keeps only the last three (`CONST_ROADMAP_STAGE_ISSUE_COMMENTS`), and the stage snapshot copies that limit. The fix-plan revision and the fix-checks model step get no item comments at all, so a decision or earlier failure reason can fail to reach them (#6189).

## What Changes

- Remove `CONST_ROADMAP_STAGE_ISSUE_COMMENTS` and `CONST_ROADMAP_STAGE_ISSUE_COMMENT_CHARS` from `src/devops_cli/config/constants.py`, and add both names to `REMOVED` in `tests/roadmap/test_roadmap_limit_classes.py`.
- Give `GitHubClient.get_issue_comments` and `StageGitHub.read_issue` all trusted comments of the issue using the `#6167` form (newest whole within budget, index lines for older comments, count of unlisted comments, and optional `comment` and `start_line` parameters for paged full reads via `CommentReader`).
- Remove the 600-character cut and 3-comment count from `_read_issue_payload` in `src/devops_cli/roadmap/stage/stage_github_snapshot.py`.
- Pass item comments from `fix_plan._attempt` into `revise_plan` and `_planner_of`, so both the fix-plan revision request and `read_comment` hold the trusted comments of the item.
- Read the item comments in `judge_round`, carry `StepComments` through `AgentInput` in `fix_checks_phases.py`, and pass them into `run_fix_step` in `fix_checks_repair.py`, so `fix-checks` gets `# Comments on the item` and `read_comment`.
- Update `docs/roadmap/stage.md` and `src/devops_cli/ai/tasks/roadmap_stage_tools_extended.md`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/toolbox`: Show newest comments whole, index older comments, and page a full comment read in `read_issue`.
- `roadmap-stage/phases`: Keep all trusted comments without cut or fixed count in `work/github/issues/<number>.json`.
- `roadmap-stage/fix-plan`: Pass the `#6167` item comments and `read_comment` tool into `revise_plan`.
- `roadmap-fix-checks`: Pass `StepComments` into `run_fix_step` so the fix-checks model step gets the item comments section and `read_comment`.

## Impact

- Code: `src/devops_cli/config/constants.py`, `src/devops_cli/github/client.py`, `src/devops_cli/roadmap/item_comments.py`, `src/devops_cli/roadmap/stage/stage_github.py`, `src/devops_cli/roadmap/stage/stage_github_snapshot.py`, `src/devops_cli/roadmap/stage/stage_tools.py`, `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/steps/fix_plan.py`, `src/devops_cli/roadmap/steps/fix_checks.py`, `src/devops_cli/roadmap/steps/fix_checks_phases.py`, `src/devops_cli/roadmap/steps/fix_checks_repair.py`
- Docs and prompts: `docs/roadmap/stage.md`, `src/devops_cli/ai/tasks/roadmap_stage_tools_extended.md`
- Tests: `tests/roadmap/test_roadmap_limit_classes.py`, `tests/roadmap/stage/test_roadmap_stage_github.py`, `tests/roadmap/stage/test_roadmap_stage_tools.py`, `tests/roadmap/stage/test_roadmap_stage_github_snapshot.py`, `tests/roadmap/implement/test_roadmap_implement_comments.py`, `tests/github/test_github_client_issue_reads.py`

## Feasibility

- `src/devops_cli/roadmap/stage/stage_github.py:166-209` cuts comments via `CONST_ROADMAP_STAGE_ISSUE_COMMENTS` (`3`) and `CONST_ROADMAP_STAGE_ISSUE_COMMENT_CHARS` (`600`), and `src/devops_cli/roadmap/stage/stage_github_snapshot.py:90,108` reuses both limits.
- `src/devops_cli/roadmap/steps/fix_plan.py:1342,1350` reads `store.comments_on(number)` for the plan-state comment only and calls `revise_plan(...)`, while `revise_plan` (`src/devops_cli/roadmap/stage/stage.py:3715`) does not accept or pass `comments_on` to `_planner_of`.
- `src/devops_cli/roadmap/steps/fix_checks_repair.py:357` calls `run_fix_step(...)` without passing `comments`, even though `run_fix_step` and `build_step_inputs` (`src/devops_cli/roadmap/implement/implement_step.py:478,2554`) already support `comments: StepComments | None`.

## Existing Tool Considered

No open tool renders GitHub issue comments with newest-in-full under a token budget, an index for older comments, and paged full reads with `read_comment`/`read_issue`. This change reuses the existing `item_comments` module (`fit_comments`, `SectionForm`, `CommentReader`, `held_comments`) and `StepComments` serializer. Cost to extend and test: ~25,000 tokens and ~2 hours.
