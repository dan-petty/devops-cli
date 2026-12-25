# Design

## Decisions

- **The helper always sets the stub.** Each test of the file runs the entry, and each run of a real `cz` has the limit. A stub that a test must ask for can be forgotten in a new test.
- **The entry, `uv`, `cz` and `git` stay real.** The stub does `exec` of its command, so the exit code of `cz` still goes through the `case` of the entry. The test for the exit code 124 still fails when the entry has no `timeout`.

## Rejected alternatives

- **A higher limit in the hook.** Rejected: the stage `pre-push` has a time budget, and a slower host fails again.
- **A fake of the subprocess call.** Rejected: the test would no longer run the entry, whose exit codes it checks.
