# Design

## Decisions
- Row 10 reads the Code Quality setup itself, so `--only 10` gives the same result.
- A live rule is kept, as for each other live rule.

## Rejected alternatives
- Remove the rule from the template of dan-petty/infra. A plan with Code Quality needs it.
- Count the line as no drift in the drift check. A `--confirm` would still write the rule.
