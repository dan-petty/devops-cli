# Design

## Decisions
- The `TMPDIR` value names the processes of a call. Each call has its own folder, so no other
  process has that value.
- SIGKILL, with no SIGTERM first: the folder of these processes goes away immediately after.
- The scan runs before each removal, not only after a failed one, because a removal can succeed and
  the folder can come back.

## Rejected alternatives
- A new session for each child and a stop of its process group. A Ctrl+C then does not reach the
  children of worker threads, and a SIGTERM to the group of the CLI leaves them.
- A scan only after a failed removal. It does not find a process that makes the folder again.
- A child subreaper (`prctl`). It does not say which call a process belongs to, and it makes the CLI
  reap each orphan.
