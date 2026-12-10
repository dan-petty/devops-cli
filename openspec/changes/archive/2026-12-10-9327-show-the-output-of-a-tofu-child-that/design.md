# Design

## Decisions

- **Print after the child ends, in `_run_tofu`.** The child keeps `capture_output=True`, so the error lines of a failed child stay available to `tofu_failure` (#9323). One place covers every verb, and the callers that read the output themselves opt out with `show=False`.

## Rejected alternatives

- **Let the child write to the terminal (`capture_output=False`).** A failed child would then have no error lines to put in the error and on its span.
