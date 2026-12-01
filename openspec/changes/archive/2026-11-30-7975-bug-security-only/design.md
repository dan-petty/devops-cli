# Design

## Decisions

- A setting of the same form as `roadmap.stage.filter`, so one filter form serves both jobs.
- The default keeps the earlier behaviour, so another environment changes nothing.

## Rejected alternatives

- The types in the code constant: the choice belongs to the owner of an environment.
- A `--filter` argument in the Job of the Service: a second place for the same choice.
