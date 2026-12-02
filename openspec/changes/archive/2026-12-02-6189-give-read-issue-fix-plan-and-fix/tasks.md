# Tasks

## 1. Remove comment caps and update read_issue and stage snapshot

Kind: behavior. Reads: `src/devops_cli/config/constants.py`, `src/devops_cli/github/client.py`, `src/devops_cli/roadmap/item_comments.py`, `src/devops_cli/roadmap/stage/stage_github.py`, `src/devops_cli/roadmap/stage/stage_github_snapshot.py`, `src/devops_cli/roadmap/stage/stage_tools.py`, `tests/roadmap/test_roadmap_limit_classes.py`, `tests/roadmap/stage/test_roadmap_stage_github.py`, `tests/roadmap/stage/test_roadmap_stage_tools.py`, `tests/roadmap/stage/test_roadmap_stage_github_snapshot.py`, `tests/github/test_github_client_issue_reads.py`. Changes: `src/devops_cli/config/constants.py`, `src/devops_cli/github/client.py`, `src/devops_cli/roadmap/item_comments.py`, `src/devops_cli/roadmap/stage/stage_github.py`, `src/devops_cli/roadmap/stage/stage_github_snapshot.py`, `src/devops_cli/roadmap/stage/stage_tools.py`, `tests/roadmap/test_roadmap_limit_classes.py`, `tests/roadmap/stage/test_roadmap_stage_github.py`, `tests/roadmap/stage/test_roadmap_stage_tools.py`, `tests/roadmap/stage/test_roadmap_stage_github_snapshot.py`, `tests/github/test_github_client_issue_reads.py`.

- [x] 1.1 Write failing tests in `tests/roadmap/stage/test_roadmap_stage_tools.py`, `tests/roadmap/stage/test_roadmap_stage_github.py`, `tests/roadmap/stage/test_roadmap_stage_github_snapshot.py`, `tests/github/test_github_client_issue_reads.py`, and `tests/roadmap/test_roadmap_limit_classes.py` covering five long comments (newest whole, older indexed, no 600-char cut), paged `read_issue(..., comment=..., start_line=...)`, uncapped snapshot comments, and removal of `CONST_ROADMAP_STAGE_ISSUE_COMMENTS` and `CONST_ROADMAP_STAGE_ISSUE_COMMENT_CHARS`
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_github.py tests/roadmap/stage/test_roadmap_stage_tools.py tests/roadmap/stage/test_roadmap_stage_github_snapshot.py tests/roadmap/test_roadmap_limit_classes.py tests/github/test_github_client_issue_reads.py`
- [x] 1.2 Implement `get_issue_comments`, update `StageGitHub.read_issue` and `StageTools.read_issue` to use `item_comments` formatting and `CommentReader` pagination, remove the two comment-limit constants and snapshot truncation, and move both constant names to `REMOVED`
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_github.py tests/roadmap/stage/test_roadmap_stage_tools.py tests/roadmap/stage/test_roadmap_stage_github_snapshot.py tests/roadmap/test_roadmap_limit_classes.py tests/github/test_github_client_issue_reads.py`

## 2. Give fix-plan revision and fix-checks item comments

Kind: behavior. Reads: `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/steps/fix_plan.py`, `src/devops_cli/roadmap/steps/fix_checks.py`, `src/devops_cli/roadmap/steps/fix_checks_phases.py`, `src/devops_cli/roadmap/steps/fix_checks_repair.py`, `tests/roadmap/implement/test_roadmap_implement_comments.py`. Changes: `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/steps/fix_plan.py`, `src/devops_cli/roadmap/steps/fix_checks.py`, `src/devops_cli/roadmap/steps/fix_checks_phases.py`, `src/devops_cli/roadmap/steps/fix_checks_repair.py`, `tests/roadmap/implement/test_roadmap_implement_comments.py`.

- [x] 2.1 Write failing tests in `tests/roadmap/implement/test_roadmap_implement_comments.py` checking that a person decision comment reaches `fix-plan` revision (`revise_plan` via `fix_plan`) and an earlier failure reason comment reaches `fix-checks` (`judge_round` -> `prepare_round` -> `agent_phase` -> `model_fix`), with the one-line `read_comment` notice when the section does not fit
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_comments.py`
- [x] 2.2 Forward `comments_on` in `fix_plan._attempt` -> `revise_plan` -> `_planner_of`, and read/pass `StepComments` across `judge_round`, `prepare_round`, `agent_phase`, and `model_fix` into `run_fix_step`
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_comments.py tests/roadmap/steps/test_roadmap_fix_plan.py tests/roadmap/steps/test_roadmap_step_fix_checks.py tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py`

## 3. Update documentation

Kind: documentation. Reads: `docs/roadmap/stage.md`, `src/devops_cli/ai/tasks/roadmap_stage_tools_extended.md`. Changes: `docs/roadmap/stage.md`, `src/devops_cli/ai/tasks/roadmap_stage_tools_extended.md`.

- [x] 3.1 Update `docs/roadmap/stage.md` and `src/devops_cli/ai/tasks/roadmap_stage_tools_extended.md` to describe `read_issue` newest-whole/indexed comments and paged full comment reads with no fixed count or character cap
  - Verification: `$ uv run devops ci docs`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
