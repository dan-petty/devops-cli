# Design

## Decisions
- Add the limit to the comment of the task, next to the three limits of #10683. The limit has the same 5% share as the no-structured-reply limit.
- Edit the sandbox file with the base file, because a test requires the sandbox config to equal the base config without credentials (#4147).

## Rejected alternatives
- Add a new check or metric for `no_facts`. The trial lasts 7 days, and a person or an agent reads the grade report at its end.
