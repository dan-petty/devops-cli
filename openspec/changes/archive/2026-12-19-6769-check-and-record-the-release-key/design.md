# Design

## Decisions
- The check runs only in a confirmed run, because a plan of a new repository has no variable yet when row 5 creates it in the same run.
- The failure text names the cause and the class of the error, never the key.
- The fingerprint is written after the seal and only when it differs.

## Rejected alternatives
- A new command `devops gh app key`: it repeats rows 5 and 6.
