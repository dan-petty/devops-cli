# Design

## Context

See `proposal.md` - Why. `SecretPlan.data()` builds the applied Secret data and omits each entry in `BLOCKING_STATES` (`src/devops_cli/k8s/secret_push.py:78,162-168`). `SecretPlan.removed_keys()` subtracts `data().keys()` and `live.foreign_keys` from `live.owned_keys` (`:170-174`), so a live key with a blocking entry falls out of `data()` and into the removed list. `removed_keys()` is the single source of removed keys for `secret_line()` (`:808`), `changed()` (`:181`) and `_needs_restart()` (`:750`).

## Goals / Non-Goals

**Goals:**

- Keep a live key whose planned entry is in a blocking state out of the removed-key list and the plan output.
- Keep a live key with no table entry in the removed-key list.

**Non-Goals:**

- Change `data()`, the apply manifest, the blocking-state rules or the refusal message.
- Change how `changed()` or the restart decision behaves for a push without problems.

## Decisions

### D1: Exclude blocking entries in `SecretPlan.removed_keys()`

In `removed_keys()`, collect the keys of entries whose state is in `BLOCKING_STATES` and subtract them from the owned live keys, together with `data().keys()` and `live.foreign_keys`. A key with no entry is not in that set, so it stays in the removed list. `data()` stays unchanged, because it feeds the apply manifest and a blocking key must not be written (`src/devops_cli/k8s/secret_push.py:162-168,760-762`). Filtering in `removed_keys()` corrects `secret_line()`, `changed()` and `_needs_restart()` at the one place that builds the list.

### D2: Keep the change inside `removed_keys()`

`secret_line()` and the command code stay as they are. No document describes the `(no row) would remove` text outside the spec, so no document changes.

## Rejected alternatives

- **Include blocking keys in `SecretPlan.data()`.** `data()` feeds the apply manifest (`src/devops_cli/k8s/secret_push.py:760-762`). A blocking entry has no accepted value (for example `DIFFERS` returns `value=None`, `:453`), so including it would write an empty or unaccepted value. The push must refuse the Secret while a key differs (`src/devops_cli/k8s/secret_push.py:78,501-504`).
- **Filter only in `secret_line()`.** `removed_keys()` would stay wrong for `changed()` (`src/devops_cli/k8s/secret_push.py:181`) and any other caller. The output would hide the defect instead of fixing the cause.
- **Mark blocking entries as unchanged or kept.** That changes the state of the plan and the refusal problem list (`PushPlan.problems()`, `src/devops_cli/k8s/secret_push.py:203-209`), and a blocking entry has no value to write.

## Risks / Trade-offs

- A key in a blocking state is in no removed list, so `changed()` no longer counts it as a removal. A push with a blocking entry refuses before it writes or restarts (`execute_push`, `src/devops_cli/k8s/secret_push.py:781-790`), so no apply or restart depends on that count.

## Open Questions

None.
