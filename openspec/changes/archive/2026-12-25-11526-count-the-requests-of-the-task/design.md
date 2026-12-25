# Design

## Context

See `proposal.md` for the motivation. The facts that shape the approach:

- `task_cmd` (`src/devops_cli/commands/roadmap_step_task.py:34-78`) opens the store, then runs `run_task` inside `job_lines_to_stderr`, `request_scope(repo=target, row="task")` and `token_permissions_scope(CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS)`. `_agent_of` (`:108-152`) is the only place of the step that builds a GitHub session, with `TaskGitHubTools(get_github_session(), ...)` at `:144-149`.
- `run_task` reads the store before it calls the agent: `runnable_tasks(store)` at `src/devops_cli/roadmap/steps/task.py:74`. So the mode `off` and `plan` runs of the step send GitHub reads with no agent, and the requests of the mode `on` run leave through the session that `_agent_of` gets.
- `install_shared_windows(repo, optional=not acts_as_github_app())` (`src/devops_cli/roadmap/shared_state.py:454-485`) resolves the tier of `valkey-roadmap`, returns `None` when `optional` and no tier, `require_sentinel` (fail closed, `SharedStateUnavailableError`), builds `RequestWindows`, turns the pod quota ledger off (`disable_quota_ledger(disabled=True)`) and installs the gate (`set_request_gate(windows.admit)`).
- The rate limiter calls the gate on each request that it paces (`src/devops_cli/github/rate_limiter.py:1134`).
- `task_cmd` ends on `DevOpsCLIError` with `_exit_code(exc)` (`src/devops_cli/commands/roadmap_step_task.py:26-31`, `:75-77`). `SharedStateUnavailableError` is a `RoadmapRunError` with exit code 75, and `tests/roadmap/test_roadmap_task_row.py:494` shows that the step ends 75 on it.
- `reset_github_rate_limiter()` (`src/devops_cli/github/rate_limiter.py:1450-1461`) clears the gate and the ledger flag, so a test of the step resets it before and after.

## Goals / Non-Goals

**Goals:**

- The task step admits each GitHub request through the shared windows of its installation, and fails closed as the other steps do.
- A new roadmap step module that creates a GitHub session fails a test until it installs the windows or enters the allowlist with its reason.
- Two tests fail before the change: the observer `RequestWindows` of the task step shows 0 spent reads, and no step gate is installed.

**Non-Goals:**

- Connecting the 16 other roadmap step modules that create a session and install no shared window (census in `proposal.md`, Feasibility). This change keeps them visible in the guard's allowlist and adds no behavior to them.
- A change to `install_shared_windows`, to `RequestWindows`, to `service.github_requests_per_hour` or to the task Job manifest.
- A gate in `devops roadmap task` (the Service row) or in `devops roadmap step task --dry-run`, which reads nothing (`roadmap_step_task.py:55-58`).

## Decisions

- **Install in the command `task_cmd`, inside the `with` block, before `run_task`.** The call is
  `install_shared_windows(target, optional=not acts_as_github_app())`, with two function-local
  imports (`from devops_cli.core.process import acts_as_github_app`,
  `from devops_cli.roadmap.shared_state import install_shared_windows`), as
  `src/devops_cli/roadmap/steps/fix_checks_phases.py:336-338` does, and the same argument as
  `src/devops_cli/roadmap/steps/review_phases.py:297`. `get_roadmap_store(target)` (`:60`) stays
  where it is: the constructor of `GitHubRoadmapStore` only sets fields
  (`src/devops_cli/roadmap/stores/github_store.py:1194-1228`), and each store read of `run_task`
  comes after the call. The command keeps no stack callback that clears the gate: the process ends
  with the command, and no other step command clears it either.
- **The guard scans the step modules and holds an allowlist with a reason per entry.**
  `tests/roadmap/test_roadmap_step_shared_windows.py` reads every module of
  `src/devops_cli/commands/roadmap_step_*.py` (21) and `src/devops_cli/roadmap/steps/*.py` (33)
  with `tests.support.trees.parse_python_file`, collects the modules with a call to
  `get_github_session` (20), and fails when one of them neither calls `install_shared_windows` nor
  is a key of `ALLOWLIST: dict[str, str]`. The shape is that of
  `tests/config/test_every_setting_has_a_reader.py:21-48`: a reason must be non-empty, and an entry
  that is no longer needed fails the test. Keys are repo-relative paths of the module
  (`path.relative_to(REPO_ROOT).as_posix()`), so the failure names the module path. After the
  change the 3 installers are joined by `src/devops_cli/commands/roadmap_step_task.py`, and the
  allowlist holds these 16 entries with their reasons:

  | Module | Reason |
  | --- | --- |
  | `src/devops_cli/commands/roadmap_step_fix_checks.py` | the `--phase` path creates the client, then `roadmap/steps/fix_checks_phases.py:338` or `:742` installs the windows before the first request |
  | `src/devops_cli/commands/roadmap_step_fix_conflict.py` | the `--phase` path creates the client, then `roadmap/steps/fix_conflict_phases.py:269` or `:611` installs the windows before the first request |
  | `src/devops_cli/roadmap/steps/comment.py` | runs inside `roadmap/steps/open.py`; the `open` step installs no shared window |
  | `src/devops_cli/roadmap/steps/docs_audit.py` | the `docs-audit` step installs no shared window |
  | `src/devops_cli/roadmap/steps/fix_checks.py` | the plan path of `devops roadmap step fix-checks` installs no shared window |
  | `src/devops_cli/roadmap/steps/fix_conflict.py` | the plan path of `devops roadmap step fix-conflict` installs no shared window |
  | `src/devops_cli/roadmap/steps/grade_check.py` | the `grade-check` step installs no shared window |
  | `src/devops_cli/roadmap/steps/infra_apply.py` | the `infra-apply` step installs no shared window |
  | `src/devops_cli/roadmap/steps/open.py` | the `open` step installs no shared window |
  | `src/devops_cli/roadmap/steps/outcome_fit.py` | the `outcome-fit` step installs no shared window |
  | `src/devops_cli/roadmap/steps/pages_health.py` | the `pages-health` step installs no shared window |
  | `src/devops_cli/roadmap/steps/ready.py` | the `ready` step installs no shared window |
  | `src/devops_cli/roadmap/steps/review.py` | the `--phase` path installs the windows at `roadmap/steps/review_phases.py:297` and `:554`; the one-process `run_review` path of `devops roadmap step review` installs none |
  | `src/devops_cli/roadmap/steps/review_facts.py` | runs inside `roadmap/steps/review_phases.py`, which installs the windows at `:297` and `:554` |
  | `src/devops_cli/roadmap/steps/usage_errors.py` | the `usage-errors` step installs no shared window |
  | `src/devops_cli/roadmap/steps/watch.py` | the `watch` step installs no shared window |

  Detect the session with an AST call to the name `get_github_session` (a `Name` or an `Attribute`
  with that id or attr), not with a text search: a mention in a docstring would satisfy a text
  search. Census of 2026-12-25 over those 54 modules: 20 call `get_github_session`, 3 call
  `install_shared_windows` (`fix_checks_phases.py`, `fix_conflict_phases.py`,
  `review_phases.py`), and 17 call the first with no call to the second. No module of the two
  folders calls `GitHubClient(` or `get_github_client`.
- **The task test uses the fakes of the existing shared-window test.** The new
  `tests/roadmap/test_roadmap_task_shared_windows.py` copies `_install_fake_tier` from
  `tests/roadmap/stage/test_stage_shared_windows.py:60-72` (a `FakeServer(server_type="valkey")`
  with `SharedState(...).write_sentinel()`, a `ValkeyCacheTier(valkey_client_on(server))`
  monkeypatched into `devops_cli.roadmap.shared_state.roadmap_state_tier`, a fixed installation
  and `RequestLimits`), and takes the `github_api` fixture (`tests/support/fakes/github.py:546`),
  which answers every GitHub session of the test and records each request in `github_api.sent`.
  The store is `InMemoryRoadmapStore` through `install_roadmap_store`, as
  `tests/roadmap/test_roadmap_task_row.py:560-576` does, and the run is in the mode `on` by
  `monkeypatch.setenv("DEVOPS_CLI_ROADMAP_TASK_MODE", "on")` (`:511`).
- **The fake agent sends one read through the process session.** The test replaces
  `devops_cli.commands.roadmap_step_task._agent_of` (the patch of
  `tests/roadmap/test_roadmap_task_row.py:516`) with a `run(chosen)` that records
  `devops_cli.github.rate_limiter._request_gate is not None`, sends one read with
  `get_github_session().rest("GET", f"/repos/{REPO}/issues")`, and returns
  `TaskRun(result="planned")` with no reply. The route answers `github_json([])`. The run then
  calls `record_stop` on the in-memory store, which sends no GitHub request, so the assertions are
  exact: the recorded gate is `True` before the first request, `observer.spent(content=False)` of a
  `RequestWindows` on the same fake store is 1 and equals `len(github_api.sent)`, and
  `get_github_rate_limiter().persist_path is None`. Before the change the gate is `None` and
  `spent` is 0, so the test fails.
- **A second test of the same module proves the fail-closed exit.** With
  `monkeypatch.setattr("devops_cli.core.process.acts_as_github_app", lambda: True)` and
  `valkey_client_on(server).execute("DEL", SENTINEL_KEY)` (`SENTINEL_KEY` of
  `devops_cli.roadmap.shared_state`), the command ends with exit 75 and `github_api.sent == []`.
  The patch of `devops_cli.core.process.acts_as_github_app` works only if the command imports
  `acts_as_github_app` inside `task_cmd`; the design fixes that import there.
- **An autouse fixture calls `reset_github_rate_limiter()`** in the new test module, as
  `tests/roadmap/stage/test_stage_shared_windows.py:51-55` does, because `install_shared_windows`
  sets a process gate and turns the ledger flag on for the rest of the process otherwise.

## Risks / Trade-offs

- [The task Job now fails closed when `valkey-roadmap` holds no sentinel or does not answer] →
  The other jobs of the Service already fail closed on the same store
  (`src/devops_cli/roadmap/stage/stage_job_phases.py:578`), and the step ends 75 so the Workflow
  retries it. A workstation run stays unblocked: `acts_as_github_app()` is false there, so
  `optional=True` and no tier installs no gate.
- [The allowlist could hide a real gap] → Each entry states its reason, and two tests fail on a
  stale entry and on an empty reason, so an entry that gets the call must go, and an entry that
  stays names who runs the module.
- [The guard checks the session call, not the requests that the module sends] → The modules of
  the set create their session with `get_github_session` (census in `proposal.md`), so the call is
  the entry point of every request those modules send. A module that reaches GitHub through
  another path, such as a store, is outside the guard; the task step's own test covers the store
  reads through the count of `github_api.sent` against `observer.spent`.

## Rejected alternatives

- **Install the windows inside `TaskGitHubTools` or `roadmap/task_github.py`** (the refined
  question of the issue) → rejected: `run_task` reads the store at
  `src/devops_cli/roadmap/steps/task.py:74`, before any tool object exists, and the mode `off` and
  `plan` runs of the step build no tools at all (`roadmap_step_task.py:71-73`). A fail-closed
  error also belongs to the boundary of the command, which already maps it to exit 75
  (`roadmap_step_task.py:75-77`, `tests/roadmap/test_roadmap_task_row.py:494`).
- **Install inside `_agent_of`** → rejected for the same reason: the store reads of `run_task`
  come before it, so the mode `off` requests would still take no place.
- **A guard over `src/devops_cli/commands/roadmap_step_*.py` only** → rejected: the session lives
  in `roadmap/steps/*.py` for 12 of the 20 modules that create one (census of `proposal.md`), so
  a new step that keeps its reads in `src/devops_cli/roadmap/steps/<name>.py` would pass.
- **A guard over all 54 step modules with no allowlist** → rejected: 16 modules install no window
  today, so the test would fail on the merged tree, and connecting them is no part of #11526.
- **A text search for `install_shared_windows` in the module source** → rejected: a docstring or a
  comment that names the function would satisfy it. The guard reads the AST, as
  `tests/roadmap/test_roadmap_runner_tools.py:169-197` does for `require_binary`.
- **A per-step unit test of the gate for each roadmap step** (the refine question of the issue) →
  rejected: a new step can omit the call and still pass its own tests; the one guard reads the
  census set.

## Open Questions

None. The three tests of the specs and the two commands of the tasks are decided above.
