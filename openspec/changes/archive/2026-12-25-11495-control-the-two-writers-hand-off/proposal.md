# Control the hand-off in the two writers test

## Why

`test_two_writers_take_turns_and_keep_both_marks` failed on a busy host with `real sleep of 0.30 s exceeded 0.25 s budget` (#11495). The second writer polls the record lock with real sleeps of 0.1 s while the first writer holds it, so the sum of the sleeps depends on the speed of the first writer.

## What Changes

- The second writer polls the lock through the `clock` fixture. Its first wait lets the first writer finish.
- The test asserts one wait of the second writer, and that the first writer sends its `PATCH` before the second writer reads the issue.

No product code changes. The change alters no behavior that a consumer observes, so it sets `skip_specs: true` and has no spec delta. It fits one pull request.

## Capabilities

None.

## Impact

One test in `tests/roadmap/test_record_lock.py`.

## Feasibility

- **The cause:** `Lock.acquire` of valkey-py calls `time.sleep(sleep)` after each refused attempt, and `ValkeyClient.lock` (`src/devops_cli/valkey/client.py`) gives `sleep=0.1`. The floor charged the old test 2 sleeps of 0.1 s on a host with a normal load.
- **The failure on demand:** with 0.5 s added to each writer inside the lock, the floor charged the old test 0.70 s and failed it. The new test passes with the same delay.

## Existing Tool Considered

The `clock` fixture of `tests/support/fakes/clock.py` and its `after_each_sleep`, which the project already has. The change builds nothing.
