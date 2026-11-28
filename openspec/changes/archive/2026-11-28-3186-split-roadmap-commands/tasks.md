# Tasks

## 1. Split roadmap commands into shared, jobs, and items modules (other)

- [x] 1.1 Create `src/devops_cli/commands/roadmap_shared.py`, `src/devops_cli/commands/roadmap_jobs.py`, and `src/devops_cli/commands/roadmap_items.py`, and update `src/devops_cli/commands/roadmap.py` and `tests/roadmap/implement/test_roadmap_implement_outside.py`.
  - Verification: `$ uv run devops ci test tests/commands/test_all_commands_help_dryrun.py tests/roadmap/implement/test_roadmap_implement_outside.py`

## 2. Update group help and verify split invariants (behavior)

- [x] 2.1 Write failing assertions in `tests/commands/test_roadmap_split.py` for `HELP.roadmap.app`, command registration, callback `__module__` ownership, and `roadmap_shared` helpers.
  - Verification: `$ uv run devops ci test tests/commands/test_roadmap_split.py`
- [x] 2.2 Update `HELP.roadmap.app` in `src/devops_cli/lang/en/help.py` to name the plan and implement pipeline and pass `tests/commands/test_roadmap_split.py`.
  - Verification: `$ uv run devops ci test tests/commands/test_roadmap_split.py`

## 3. Documents (documents)

- [x] 3.1 Regenerate CLI documentation with `uv run devops docs generate` and verify with `uv run devops ci docs`.
  - Verification: `$ uv run devops ci docs`

Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
