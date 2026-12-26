# Proposal: The stop test signals only after the child is recorded

## Why

`test_a_stop_on_the_thread_that_waits_for_the_child_does_not_block_its_output` in `tests/core/test_process.py` fails at times in CI. On 2026-12-25 it made one run on `main` and one run of a pull request red, with no change to its code. The child writes its pid file as soon as it runs, and the test then sends the stop signal. On a busy runner the signal can come before the runner recorded the child. The stop then finds no child, and the test ends at its limit of 60 s with `TimeoutExpired`.

The test has a second race with the same sign: a signal that comes just before the main thread starts to wait is handled only at the limit. #11637 has that case. This change does not touch it.

## What Changes

- `tests/core/test_process.py`: the child of this test reads one line of input before it writes its pids. The runner writes the input after it records the child, so the signal comes only when the stop can find the child.
- `test_a_signal_stop_keeps_the_output_when_a_lost_grandchild_holds_the_pipe` in the same file has the same race: its child sends the signal 0.2 s after it starts. That child now reads one line first too.

## Capabilities

No requirement changes. No code of `src/` changes.

## Impact

A red shard no longer comes from this race, so `main` and the pull requests of the roadmap Service keep a green check.

## Existing Tool Considered

`test_the_stop_of_the_process_interrupts_a_child_with_a_grace_and_ends_the_others_as_before` in the same file already uses this step. The change adds no helper and no dependency.
