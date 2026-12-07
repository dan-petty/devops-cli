# Design

## Decisions

### An absent count is left out

A line with no `model_calls` is different from a line with 0, as for `plan_calls` (#5166). The field is `int | None` with the default None, and `counts()` skips None.

### The count sits after plan_calls

The counts follow in the order that the job gives them. `model_calls` follows `plan_calls`, so the existing counts keep their order.

### The rules move into the contract rows

`docs/roadmap/job-success.md` is generated from `JOB_RESULTS`, so the lost rules go into the `counts_and_names` text of the `stage` and `fix_checks` rows and the page is regenerated.

## Rejected alternatives

- Write `model_calls=0` when the count is unknown. Rejected: it divides a ratio by a count of 0 calls that were not zero.
- Run an attempt context in the publish container. Rejected: the agent phase already records `requests`, and a second count would differ.
