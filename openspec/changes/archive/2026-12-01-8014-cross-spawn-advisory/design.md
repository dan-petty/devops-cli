# Design

## Decisions

- **An npm override sets `cross-spawn` to 7.1.0.** `@fission-ai/openspec` names exactly 7.0.6 up to its newest release 2.2.0, so no update of that package fixes the finding.
- **Remove the override when a release of OpenSpec accepts 7.1.0.**

## Rejected alternatives

- **An ignore entry for the advisory.** A fixed release exists.
- **Major release 8.0.0.** It changes the major version that OpenSpec uses, and the advisory is fixed in 7.1.0.
