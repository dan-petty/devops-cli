# Design

## Decisions
Renew the three rows to one date, 2027-01-31, so that one review covers them.

## Rejected alternatives
- **Remove the exception of the agent egress now.** Rejected: the agent phase gets its hook repositories from public hosts, and the list of named hosts (#11328) does not exist.
- **Put the CRITICAL gate on the devtools image now.** Rejected: the image holds 2 CRITICAL findings that have a fix, in tools that this project does not build, so the gate stops each build.
