# Proposal

## Why

The roadmap step `task` sends its GitHub requests outside the shared request windows of `valkey-roadmap` (#11526). `install_shared_windows` (`src/devops_cli/roadmap/shared_state.py:454`) makes the GitHub session of a process charge each request against the windows that every job of the Service shares, and the steps `implement`, `stage`, `fix-checks`, `fix-conflict` and `review` call it. `src/devops_cli/commands/roadmap_step_task.py` does not, so the requests of a task pod take no place in the budget of `service.github_requests_per_hour`, and the module text of `src/devops_cli/roadmap/task_github.py:3-5` is not true in a pod of this step. The agent of the task job selects its own reads, so the count has no limit that the other jobs see: 61 requests in one hour on 2026-12-25.

Related: #9397 (merged), which built the shared request windows (`openspec/changes/archive/2026-12-11-4563-shared-github-budget`).

## What Changes

- `devops roadmap step task` installs the shared request windows of its installation before it sends its first GitHub request, with the call and the pattern that `devops roadmap step review` uses (`src/devops_cli/roadmap/steps/review_phases.py:297`, `src/devops_cli/roadmap/steps/fix_checks_phases.py:336-338`): `install_shared_windows(repo, optional=not acts_as_github_app())` in the process that runs the step. A process that acts as the GitHub App and meets a `valkey-roadmap` with no sentinel ends with exit 75 and sends no GitHub request, as the other steps do; a run on a workstation with no `roadmap.state.url` installs no gate.
- `install_shared_windows` turns the quota ledger file of the pod off, so the shared windows of the installation are the only budget that the task pod charges.
- `tests/roadmap/test_roadmap_task_shared_windows.py` runs the task step over a fake GitHub API and a `valkey-roadmap` fake that holds the sentinel, and asserts that the process gate is installed before the step's first request, that the one GitHub request of the run holds exactly one place in the observer `RequestWindows` of the same store, and that the pod keeps no quota ledger file.
- `tests/roadmap/test_roadmap_step_shared_windows.py` is a guard over the roadmap step modules: a module of `src/devops_cli/commands/roadmap_step_*.py` or `src/devops_cli/roadmap/steps/*.py` that creates a GitHub session SHALL call `install_shared_windows` or be an allowlist entry with its reason.
- No document names the budget of the task step, and the module text of `src/devops_cli/roadmap/task_github.py` becomes true, so the change edits no document and no manifest.

The behavior of a `devops roadmap step` command and the budget of the Service are observable, so the change carries a spec delta on `roadmap-task-row`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-task-row`: the step `task` counts its GitHub requests in the shared request windows of its installation, and a roadmap step module that creates a GitHub session names a call to `install_shared_windows` or an allowlist entry with its reason.

## Impact

- `src/devops_cli/commands/roadmap_step_task.py`: the step installs the shared request windows in its process.
- `tests/roadmap/test_roadmap_task_shared_windows.py` and `tests/roadmap/test_roadmap_step_shared_windows.py`: new tests.
- The task Job of the roadmap Service reads `valkey-roadmap` (the sentinel) before its first GitHub request and shares the hourly budget of `service.github_requests_per_hour` with the other jobs. The rollout needs a store that holds `roadmap:v1:sentinel`, as the other jobs of the Service already need.
- No dependency changes, no manifest change and no change to `service.github_requests_per_hour`.

## Feasibility

**Premise verdict:** holds

The premise was confirmed against the working tree and its tests, not from the issue text:

- `git grep -n install_shared_windows -- src/devops_cli` names `roadmap/stage/stage_job_phases.py:578`, `:1397`, `roadmap/steps/fix_checks_phases.py:338`, `:742`, `roadmap/steps/fix_conflict_phases.py:269`, `:611`, `roadmap/steps/review_phases.py:297`, `:554` and `commands/roadmap_jobs.py:259`, `:384`, `:498`, `:1656`, `:1740`. No line names `commands/roadmap_step_task.py` or a module that it calls.
- `src/devops_cli/commands/roadmap_step_task.py:59-74` runs `run_task` with no call to `install_shared_windows`, and `_agent_of` (`:117`, `:145`) builds `TaskGitHubTools(get_github_session(), ...)` from the process session.
- `src/devops_cli/roadmap/task_github.py:3-5` says the session "paces and charges the request against the Service budget (`service.github_requests_per_hour`) as for every other read". Without a gate the rate limiter paces the request and charges it to the ledger of the pod only (`src/devops_cli/github/rate_limiter.py:1134`: the gate is called when `_request_gate` is not None).
- The function that the fix reuses exists and is called by the other steps: `install_shared_windows` (`src/devops_cli/roadmap/shared_state.py:454-485`) fails closed (`require_sentinel`, `:481`) and installs the gate with `set_request_gate(windows.admit)` (`:484`).
- The one command of the task job and its tests exist: `tests/roadmap/test_roadmap_task_row.py:395`, `:519`, `:531` run `devops roadmap step task` with `InMemoryRoadmapStore`; the shared-window test pattern exists at `tests/roadmap/stage/test_stage_shared_windows.py:60-107`.

The repository records one limit of the guard, so the guard's claim is narrower than "every roadmap step". Census of 2026-12-25 over the set that the issue names (the roadmap step modules), by AST-free text search of the module sources:

```text
src/devops_cli/commands/roadmap_step_*.py   21 modules
src/devops_cli/roadmap/steps/*.py           33 modules
total                                       54 modules
call get_github_session(                    20 modules
call install_shared_windows(                 3 modules
session and no install                      17 modules
```

The 17 are `commands/roadmap_step_fix_checks.py`, `commands/roadmap_step_fix_conflict.py`, `commands/roadmap_step_task.py`, `steps/comment.py`, `steps/docs_audit.py`, `steps/fix_checks.py`, `steps/fix_conflict.py`, `steps/grade_check.py`, `steps/infra_apply.py`, `steps/open.py`, `steps/outcome_fit.py`, `steps/pages_health.py`, `steps/ready.py`, `steps/review.py`, `steps/review_facts.py`, `steps/usage_errors.py` and `steps/watch.py`. This change connects `commands/roadmap_step_task.py` only. The other 16 stay as the guard's allowlist, each with its reason, so the guard fails for a new step module and never for the 16 that this change does not touch.

## Existing Tool Considered

The alternatives check of 2026-12-25 in the issue body gives the verdict none and names no tool, and the fix needs no library: it wires the step to the project's own `install_shared_windows` (`src/devops_cli/roadmap/shared_state.py:454`) and `RequestWindows` (`:482`), which the other steps already use. The change builds no rate limiter and deletes no internal code. The cost of the two tests is small: they reuse the fakes that `tests/roadmap/stage/test_stage_shared_windows.py` and `tests/support/fakes/github.py` give, with no new fake. The change fits one pull request.
