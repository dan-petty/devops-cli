# Tasks

## 1. The task step admits its GitHub requests through the shared windows

Kind: behavior. Changes: `src/devops_cli/commands/roadmap_step_task.py`, `tests/roadmap/test_roadmap_task_shared_windows.py`.

- [ ] 1.1 Add `tests/roadmap/test_roadmap_task_shared_windows.py` with the module fixture of `reset_github_rate_limiter()` (`tests/roadmap/stage/test_stage_shared_windows.py:51-55`), a copy of `_install_fake_tier` on a `FakeServer(server_type="valkey")` that holds the sentinel (`tests/roadmap/stage/test_stage_shared_windows.py:60-72`), the `github_api` fixture with a route that answers `GET /repos/<repo>/issues` with `github_json([])`, an `InMemoryRoadmapStore` with one ready due `type/task` item installed through `install_roadmap_store`, the mode `on` by `DEVOPS_CLI_ROADMAP_TASK_MODE`, and the patch of `devops_cli.commands.roadmap_step_task._agent_of` as `tests/roadmap/test_roadmap_task_row.py:505-518` does. The fake `run(chosen)` records `devops_cli.github.rate_limiter._request_gate is not None`, sends one read with `get_github_session().rest("GET", f"/repos/{REPO}/issues")`, and returns `TaskRun(result="planned")` with no reply. Write three tests: the first asserts that the recorded value before the first request is `True` and that `get_github_rate_limiter().persist_path is None`; the second asserts that an observer `RequestWindows` on a `valkey_client_on(server)` of the same store shows `spent(content=False) == 1 == len(github_api.sent)`; the third deletes `SENTINEL_KEY`, patches `devops_cli.core.process.acts_as_github_app` to `lambda: True`, runs `devops roadmap step task --repo <repo> --item <number>` through `CliRunner` and `roadmap_app`, and asserts exit code 75 and `github_api.sent == []`. The first and the second tests fail before the implementation
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_task_shared_windows.py`
- [ ] 1.2 In `task_cmd` of `src/devops_cli/commands/roadmap_step_task.py`, make the first statement of the `with` block that holds `run_task` (`:61-74`) the call `install_shared_windows(target, optional=not acts_as_github_app())`, with the function-local imports `from devops_cli.core.process import acts_as_github_app` and `from devops_cli.roadmap.shared_state import install_shared_windows`, as `src/devops_cli/roadmap/steps/fix_checks_phases.py:336-338` and `src/devops_cli/roadmap/steps/review_phases.py:297` do. Keep `get_roadmap_store(target)` where it is, add no reset callback, and change no message, option or docstring of the command. Then run `uv run devops docs generate` and commit only what it changes (none expected)
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_task_shared_windows.py tests/roadmap/test_roadmap_task_row.py`
  - Verification: `$ uv run devops docs generate`

## 2. Guard the roadmap step modules

Kind: test-only edits. Changes: `tests/roadmap/test_roadmap_step_shared_windows.py`.

- [ ] 2.1 Add `tests/roadmap/test_roadmap_step_shared_windows.py`. It reads each module of `src/devops_cli/commands/roadmap_step_*.py` and `src/devops_cli/roadmap/steps/*.py` with `tests.support.trees.parse_python_file`, collects the modules that hold a call to `get_github_session` (20 of the 54 modules), and asserts that each such module holds a call to `install_shared_windows` (4 after task 1.2) or is a key of `ALLOWLIST: dict[str, str]`. `ALLOWLIST` holds the 16 entries and their reasons of the table of `design.md`, keyed by the path of the module relative to `REPO_ROOT` of `tests.support.paths`. Add a second test that fails on a stale entry (a key whose module is not one of the scanned modules, holds no call to `get_github_session`, or holds a call to `install_shared_windows`) and names the entry. Add a third test that fails on an entry whose reason is empty. The failure message of the first test names the path of the module
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_step_shared_windows.py`
  - Verification: `$ git grep -lE "get_github_session" -- "src/devops_cli/commands/roadmap_step_*.py" "src/devops_cli/roadmap/steps/*.py"`
- [ ] 2.2 Run the whole suite of the roadmap and command tests once, so that the new gate of the task step meets no test that reads GitHub after it
  - Verification: `$ uv run pytest -n 4 tests/roadmap tests/commands`

## Workflow follow-up

- Work outside #11526: the 16 step modules of the `ALLOWLIST` of `tests/roadmap/test_roadmap_step_shared_windows.py` still create a GitHub session with no call to `install_shared_windows`. The reasons of the entries name which module installs the windows in the same process and which step installs none. The review agent files the follow-up issue that names each of the 16 and its reason, since this change connects the task step only.
- Pending an agent: run `uv run pytest -n 4 tests/roadmap/test_roadmap_task_shared_windows.py tests/roadmap/test_roadmap_step_shared_windows.py` on the default branch after the merge, and post the passed count in one comment on the item.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
