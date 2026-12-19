# Design

## Decisions
Change the bucket in the kind registry and in the guard constant. Reuse `devops store get` for reading.

## Rejected alternatives
A new read command: `devops store get` already reads any kind.
