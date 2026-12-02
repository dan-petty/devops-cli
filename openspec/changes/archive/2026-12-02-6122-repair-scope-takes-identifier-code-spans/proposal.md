# Proposal

## Why

Issue #6122 reports that the repair scope of the `fix-checks` step takes every plan code span with no space as a path. A task that names the identifier `in_runner` puts that identifier in the scope, so a log that names only the identifier is in scope. The fix-checks job and the implement repair loop then spend a repair turn on a log that names no file of the plan.

## What Changes

- `repair_scope` keeps a plan code span only when the span holds no space and the span holds a slash, a known file suffix, or names a file under the checkout root.
- `is_plan_path` holds the plan path rule in the implement size module, and `plan_file_count` and the repair scope share it.
- `repair_scope` takes a required `root: Path` argument, and `check_scope` passes the worktree of its step.
- A span with a space stays out of the scope, because the space test guards both the suffix rule and the root file test.
- An identifier span such as `in_runner` leaves the repair scope, so a log that names only the identifier is out of scope and gets no repair turn.
- The outside-plan check keeps its own rule, because `plan_paths` stays unchanged.
- The repair-scope tests and the fix-checks cause tests pass a root, and one case names only the identifier `in_runner`.
- The group verify runs the test module of the caller `check_scope`, so a caller that passes a wrong root fails the group.
- The capability `roadmap-fix-checks` gains one requirement for the path rule of the repair scope.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-fix-checks`: The repair scope holds only a plan span that is a path

## Impact

- Code: `src/devops_cli/roadmap/implement/implement_size.py`, `src/devops_cli/roadmap/implement/implement_fix_scope.py`, `src/devops_cli/roadmap/steps/fix_checks.py`
- Tests: `tests/roadmap/implement/test_roadmap_implement_fix_scope.py`, `tests/roadmap/steps/test_fix_checks_cause.py`

## Feasibility

- `probes` reads: The path `src/devops_cli/roadmap/implement/implement_fix_scope.py` is a file of the staging commit. The defect sits at `src/devops_cli/roadmap/implement/implement_fix_scope.py:44:` `paths = sorted(path for path in plan_paths(groups) if " " not in path)`.
- `read_file` on `src/devops_cli/roadmap/implement/implement_fix_scope.py` showed `class RepairScope:` at line 25 and `def repair_scope(groups: Iterable[TaskGroup], folder: str) -> RepairScope:` at line 41, with no root argument and no path test.
- `read_file` on `src/devops_cli/roadmap/implement/implement_size.py` showed `def plan_file_count(tasks_md: str) -> int:` at line 85 and `return len({span for span in _CODE_SPAN.findall(tasks_md) if _PATH.fullmatch(span)})` at line 87. `search_code` for `is_plan_path` found no match, so the group creates that function.
- `_PATH` holds the staged value at `src/devops_cli/roadmap/implement/implement_size.py:32:` `r"[\w.-]+(?:/[\w.-]+)+|[\w-]+\.(?:md|py|yaml|yml|toml|json|txt|cfg|ini|sh|lock)"`.
- `read_file` on `src/devops_cli/roadmap/steps/fix_checks.py` showed `def check_scope(worktree: Path, item_num: int, log: str, is_stage_plan: bool) -> ScopeVerdict:` at line 217 and the call at `src/devops_cli/roadmap/steps/fix_checks.py:233:` `scope = repair_scope(groups, change.relative_to(worktree).as_posix())`, so the caller holds the worktree that becomes the root.
- `read_file` on `src/devops_cli/roadmap/implement/implement_strays.py` showed `def plan_paths(groups: Iterable[TaskGroup]) -> frozenset[str]:` at line 45 and `return frozenset().union(*(_named(group) for group in groups))` at line 48, so `plan_paths` stays unchanged and the outside-plan check keeps its own rule.
- `probes` reads: The path `implement_strays.py` is no file at the root of the staging commit. These files of the commit are candidates: `src/devops_cli/roadmap/implement/implement_strays.py:45:` `def plan_paths(groups: Iterable[TaskGroup]) -> frozenset[str]:`. No commit in the history deleted or renamed it.
- `search_code` for `repair_scope(` found one production call site and five test call sites: `tests/roadmap/implement/test_roadmap_implement_fix_scope.py:30:` `scope = repair_scope(parse_task_groups(TASKS), FOLDER)` and `tests/roadmap/steps/test_fix_checks_cause.py:108:` `return repair_scope(parse_task_groups(PLAN), FOLDER)`. The group passes `tmp_path` at each of them.
- `read_file` on `tests/roadmap/steps/test_roadmap_step_fix_checks.py` showed `def test_check_scope_helper(tmp_path: Path) -> None:` at line 820, which runs `check_scope` with `tmp_path` as the worktree, so the group verify runs that module.
- `probes` reads: The path `src/devops_cli/flow.py` is no file of the staging commit. No commit in the history deleted or renamed it. The example path of the issue is no file of the tree, so the new test names `src/devops_cli/roadmap/step_files.py`, which holds `class TaskGroup:`.
- The log of the issue sits in the fixture at `tests/roadmap/steps/test_fix_checks_cause.py:86:` `"TypeError: _run_pr_review_workflow() missing 1 required keyword-only argument: 'in_runner'"`, and its `PLAN` names the identifier `test_a_review_in_the_runner_pod_keeps_the_sandbox` in a code span, so the identifier enters the scope today.
- `repair_scope` needs a checkout of the repository: the new `root` argument tests each span with `Path.is_file` under that root, and the tests give a `tmp_path` that holds `Makefile`.
- `check_scope` needs a checkout of the repository: it reads `tasks.md` of the change folder under the `worktree` that it holds, and it passes that worktree as the root.
- The group verify runs `uv run devops ci test`, and the runner image holds `uv`, `devops` and `pytest`. The pod sets `readOnlyRootFilesystem: true`, `capabilities.drop: ALL` and `runAsNonRoot: true`, so the plan adds no failure class, no new program and no pod setting.
- The first check of the implementation is `uv run devops ci test tests/roadmap/implement/test_roadmap_implement_fix_scope.py`, which fails before the change and passes after it.
- `read_spec` on `roadmap-fix-checks` listed 36 requirements, and none holds the name `The repair scope holds only a plan span that is a path`. Its purpose names plan scope confinement.
- `read_issue` for #6521 answered closed (completed), and its last comment releases the held bug fixes, so the dependency is delivered. `find_issues` for `repair_scope` listed this issue only, so no open item overlaps.
- The issue body holds no `Acceptance criteria` list of a person: its list sits under `Expected behavior`, and the `Acceptance criteria` heading sits inside the refine block, so `criteria` is empty.

## Existing Tool Considered

No open tool separates a path span from an identifier span: the alternatives check names `pathvalidate`, which checks the syntax of a path only. The change reuses the plan path rule of the implement size module, so it builds one small function: about 2,000 output tokens to build, about 300 tokens for each later change, and about 1 hour elapsed. The change deletes no module.

## Dependencies

- #6521: it came first because the hold kept every incremental change to the stage, implement and fix-checks jobs out of the work; a person closed it on 2026-11-30 and released the held bug fixes, so this item goes on.
