# Tasks

## 1. The log line

- [x] 1.1 Add `test_a_long_wait_writes_one_line_that_names_the_full_window` and `test_a_short_wait_writes_no_line` to `tests/roadmap/test_shared_state.py`
- [x] 1.2 Let `_take` give the name of the full window that has room last, and let `admit` write the line after `CONST_ROADMAP_WINDOW_WAIT_LOG_SECONDS`

## 2. The near-cap skip

- [x] 2.1 Add `test_the_free_part_is_the_one_of_the_fuller_hourly_window` and `test_a_full_write_window_leaves_no_free_part`
- [x] 2.2 Add `RequestWindows.remaining_ratio`, and give it to the sweep in `src/devops_cli/commands/roadmap_jobs.py`

## 3. Documents

- [x] 3.1 Correct item 20 and the part on the coordination keys in `docs/CLUSTER.md`, and the row BG1 in `docs/SERVICE_PATTERNS.md`
