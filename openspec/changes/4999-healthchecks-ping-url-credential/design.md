# Design

## Decisions

- The credential is optional, as `mattermost.alerts_hook` is: a push with no value skips the entry, so the owner can push before the Healthchecks account exists.
- The row is not in `src/` or in the fixture. The invariant test `test_no_moved_stack_rows_remain` forbids an `infra` row in `src/`, and the cluster row is data of the environment tree (#378). A fixture row would only test the generic push path.
- The hosted Healthchecks.io free tier is the receiver. It adds no service for the owner to run.

## Rejected alternatives

- A row in `src/devops_cli/k8s/cluster_secrets.py`: the invariant test fails on it.
- A literal URL in a committed file: a secret in git.
- A required credential: every push fails for a person with no Healthchecks account.
