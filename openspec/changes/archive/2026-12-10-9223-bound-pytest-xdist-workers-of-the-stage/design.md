# Design

## Decisions

- **A plain value `"1"`, checked by the policy.** It follows the runner. The policy requires that the value equals the CPU limit on the `agent` container of a stage Job, so a change of the limit without the value is refused.
- **One commit for the CronJob and the policy.** The policy refuses a stage Job that sets a name that its list does not hold.

## Rejected alternatives

- **The Downward API (`resourceFieldRef` with `limits.cpu`).** The policy refuses `resourceFieldRef`.
