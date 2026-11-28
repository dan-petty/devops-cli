# Design

## Decisions
- Register job and item callbacks on `app` in `src/devops_cli/commands/roadmap.py` using `app.command("<name>", help=...)(callback)`, matching the existing pattern in `src/devops_cli/commands/roadmap_eval.py:27-35`. Because `OTelTyper.command` uses `functools.wraps(f)` (`src/devops_cli/core/cli.py:328`), each registered callback retains `__module__ == "devops_cli.commands.roadmap_jobs"` or `"devops_cli.commands.roadmap_items"` while keeping all commands directly in `app.registered_commands`.
- Place `repair_cmd` in `src/devops_cli/commands/roadmap_jobs.py` (it repairs stalled job records) and `plan_recheck_cmd`, `follow_cmd`, and `registries_cmd` in `src/devops_cli/commands/roadmap_items.py` alongside `plan_check_cmd` and `explain_cmd`.
- Define `_exit_on_failure`, `_target`, `_open_store`, `_one_mode`, `_refuse`, `RepoOption`, and `RefOption` in `src/devops_cli/commands/roadmap_shared.py` so both `roadmap_jobs` and `roadmap_items` import them without circular imports with `roadmap.py`.
- Re-export `run_cmd`, `registries_cmd`, and `run_roadmap_command` in `src/devops_cli/commands/roadmap.py`'s `__all__` for existing callers (`tests/github/test_gh_issues_milestones_labels_runs_dry_run.py:33`, `tests/commands/test_roadmap_registries.py:134`, `tests/roadmap/test_roadmap_run_due_table.py:16`), and update `tests/roadmap/implement/test_roadmap_implement_outside.py:139,371` to patch the modules where those functions are called.

## Rejected alternatives
- **Use sub-Typers `jobs_app` and `items_app` merged via `app.add_typer(jobs_app)`**: Rejected because `src/devops_cli/commands/roadmap_eval.py:27-35` and `roadmap_step.py:10-18` already establish the flat callback-import registration pattern across the `roadmap` command family.
- **Keep shared helpers in `src/devops_cli/commands/roadmap.py`**: Rejected because `roadmap.py` imports `roadmap_jobs` and `roadmap_items`, so importing helpers from `roadmap.py` would create a circular import.
- **Keep `retitle`, `consolidate`, `repair`, or `plan-check` in `roadmap.py`**: Rejected because leaving commands in the entry-point module keeps it coupled to job and item implementations rather than pure registration.
