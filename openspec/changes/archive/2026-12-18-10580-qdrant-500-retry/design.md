# Design

## Decisions
- Decide by status alone, as the spec already requires: 500 is transient. A word in the body does not decide (#6757).
- Keep the run-level retry in Argo: the exit code 75 for a transient failure already exists.

## Rejected alternatives
- Retry a 500 only when the body says "timed out": a word in the body must not decide.
- Add a second Argo expression for a Qdrant error: the exit code 75 already carries the meaning.
