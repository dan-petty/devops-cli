# Spec Delta

## ADDED Requirements

### Requirement: A Ctrl+C while a child starts stops its tree
The process runner SHALL hold SIGINT while it starts a child in the main thread, SHALL put the first handler back once the child is recorded or when the start raises, and SHALL send a held SIGINT again after the restore, so that the child tree stops as it does for a later Ctrl+C. The first handler SHALL be the same object after the call. A call in a worker thread, and a first handler that `signal.getsignal` gives as None, SHALL hold nothing.

#### Scenario: A Ctrl+C after a late exec
- **WHEN** `uv run pytest tests/core/test_process.py` presses Ctrl+C when the child has written its pid and the start returns 0.5 s after the exec
- **THEN** `run_subprocess` raises `KeyboardInterrupt`, the child and its grandchild stop, and the signal records start with `int` and hold `term`

#### Scenario: A Ctrl+C before the record of the child
- **WHEN** the same Ctrl+C comes and `_record_child` returns 0.5 s late
- **THEN** the same result holds

#### Scenario: The handler stays
- **WHEN** a call ends normally, or a Ctrl+C stops it, in the main thread
- **THEN** `signal.getsignal(signal.SIGINT)` is the object that it was before the call

#### Scenario: A worker thread
- **WHEN** `run_subprocess` runs in a worker thread
- **THEN** it returns the `CompletedProcess` and raises no `ValueError`
