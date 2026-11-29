# Design

## Decisions

- Extract `_archive_change(cwd: Path, number: int) -> Path` in `tests/roadmap/steps/test_roadmap_step_fix_conflict.py` and remove an existing archive destination with `shutil.rmtree(destination)` before `shutil.move(active, destination)`.

## Rejected alternatives

- Adding a `folders` argument to `run_fix_conflict`: `repair_round` already uses a unique temporary directory per call.
- Suffixing archive directories with unique strings: existing tests assert the exact fixed archive path `2026-11-21-<number>-test-cap`.
