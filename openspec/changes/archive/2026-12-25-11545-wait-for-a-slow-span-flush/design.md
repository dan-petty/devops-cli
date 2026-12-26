# Design

## Decisions

- **The bound is `THREAD_HANDOFF_BOUND_SECONDS`.** It is the bound of each wait of a test for another thread, so the fake adds no constant of its own.
- **The answer of `flush` decides.** `flush` returns False when an export did not end by the deadline. The fake raises on that answer.
- **`flush_before_reads` keeps its one argument.** A test that needs a short deadline gives it in its own callable.

## Rejected alternatives

- **A daemon thread that runs the flush, with a deadline of its own.** The design in the issue has it, because `flush` returned nothing when the design was written. `flush` holds its deadline also when a provider ignores it (#9992), and it now returns the result, so a second deadline adds nothing.
- **A longer deadline in the product.** Rejected: a command would wait longer at its exit for a collector that does not answer.
