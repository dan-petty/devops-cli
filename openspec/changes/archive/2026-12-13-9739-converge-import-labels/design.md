# Design

## Decisions

### The counts keep the addresses of the imports

`parse_plan_counts` appends the address of each change with a true `change.importing` to `imported`, and sets `imports` to its length. The count does not change: it was `sum(bool(change.importing))`. `imported` takes part in the equality of `PlanCounts`, as `added`, `changed` and `destroyed` do.

### One function gives the lines of the plan list

`planned_change_labels(counts)` returns `(labels, address)` for each address of `details`, in plan order. `PlannedChange` keeps the `change.actions` of each change, and `_action_labels` makes the labels from them. A delete and a create together are `replace`, and a delete alone is `destroy`. Each other action keeps its own name, such as `create`, `update` or the `forget` of a `removed` block. `no-op` and `read` get no label.

`import` comes first when the address is in `imported`. An address with no label, such as a `no-op` or `read` change with no import, gets no line. `_print_planned_changes` prints each pair with `MESSAGES.tf.converge_plan_change`. The function is public, so a test of the list does not import a private name (docs/TESTING.md).

## Rejected alternatives

- Skip each `no-op` change. Rejected: a real import with no change has the action `no-op` (`parse_plan_counts` docstring, `src/devops_cli/tf/converge.py:160-161` at `origin/main`), so the list would lose it.
- Label only `create`, `update`, `delete` and an import, and print no line for each other action. Rejected: the `forget` action of a `removed` block removes a resource from the state. `parse_plan_counts` does not count it, so the plan list is the only place where the review sees it.
- Remove `no-op` and `read` changes from `details`. Rejected: `details` holds the before and after of each change of the plan for the check of what changes (`src/devops_cli/tf/converge.py:94` at `origin/main`). Which lines the review list shows is a rule of the print, not of the counts.
