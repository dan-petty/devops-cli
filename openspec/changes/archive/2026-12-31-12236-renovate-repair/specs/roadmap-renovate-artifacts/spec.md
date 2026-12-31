## REMOVED Requirements

### Requirement: Select bot pull requests with a failed uv.lock check
**Reason**: Renovate writes `renovate/artifacts` as a commit status, and the command read check runs, so it selected none. `roadmap-renovate-repair` reads both.
**Migration**: None. The row `watch` files the issue.

### Requirement: Reuse open issues, file via intake, and stay idempotent
**Reason**: `roadmap-renovate-repair` holds the rule for one issue for each update.
**Migration**: None. The row `watch` files the issue.
