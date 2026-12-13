# Proposal: #9537

## Why
Rule RL4 in `docs/SERVICE_PATTERNS.md` said that a Job does not count an eviction as a failure, with `podFailurePolicy` on `DisruptionTarget`, and named no exception. The admission policy accepts a runner Job only with `backoffLimit: 0` and no `podFailurePolicy`, so no runner Job can meet RL4. A preempted `docs-audit` pod failed its Job with no new attempt.

## What Changes
- `docs/SERVICE_PATTERNS.md`: RL4 says that a stage Job ignores an eviction, that a runner Job runs its pod once, and that a lost run gets a new Job only from the row of its job. The Check column names tests that exist.
- `docs/CLUSTER.md`: the section Runner Jobs gets the item **A lost run**. It gives the next attempt of each row, and says that `infra-apply` gets none.
- Spec `roadmap-implement-runner`: one added requirement states the rule.

## Capabilities
Modified: `roadmap-implement-runner` (one added requirement).

## Impact
No change of behavior and no change of a security check. The admission policy stays as it is.

## Feasibility
Loki holds 29 days of events of namespace `devops`. They show 4 preempted `docs-audit` pods, all on 2026-12-12, in 186 `docs-audit` Jobs, and no preemption of another row. Each lost run was covered by a later push 2 minutes to 2.3 hours later. `roadmap.docs_audit.mode` is `plan` and writes nothing. The 12 `Evicted` events are `EmptyDir` usage of `implement` and `stage` pods, which set no `DisruptionTarget`. `infra-apply` cannot take a second pod: `_settle` in `src/devops_cli/infra/apply.py` uncordons a node only when it was not cordoned before the run, so a second pod never uncordons a node that the first pod cordoned.

## Existing Tool Considered
Kubernetes `podFailurePolicy` (option 2 of the issue) would give a replacement pod. It needs an exception in the admission policy, a new `RunnerUnit` field and a bound by `activeDeadlineSeconds` only, for at most 4 saved runs, and it is unsafe for `infra-apply`. Argo Workflows `retryStrategy` covers no runner Job. No code is built.
