# Design

## Decisions

- **Use the `person_caller` fixture on the test.** It removes every agent, CI and cluster marker for the test, so the verifier is `human` in any shell.

## Rejected alternatives

- **Set the markers by hand in the test.** The fixture already owns the marker list, so a second list would drift from it.
