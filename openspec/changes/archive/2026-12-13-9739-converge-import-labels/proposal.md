# Proposal: #9739

## Why

The plan list that `devops tf converge` prints for the second-agent saved-plan review labels `no-op` resources as imports (#9739). On 2026-12-13, the first converge run on a GitHub settings root printed 44 `import:` lines for a plan with 4 imports. The review cannot trust the list and must read `tofu show` to find the real imports.

Cause at `origin/main` c753ca1c1: `parse_plan_counts` puts each entry of `resource_changes` in `PlanCounts.details`, also a `no-op` change and a data source `read`. It counts the imports from `change.importing` (`src/devops_cli/tf/converge.py:201`), but it does not keep their addresses. `_print_planned_changes` labels each address that is not added, changed or destroyed as `import` (`src/devops_cli/tf/converge.py:636`). An import that also updates its resource shows only `update`.

## What Changes

- `PlanCounts` gets `imported`: the address of each change with `importing`, in plan order. `imports` is its length.
- `PlannedChange` gets `actions`: the `change.actions` of the change.
- `planned_change_labels` gives the labels and the address of each line of the plan list. A change with `importing` gets `import`, also with its create or update (`import, update`). A `no-op` or `read` change with no import gets no line. The labels `create`, `update`, `destroy` and `replace` do not change. Each other action gets a line with its own name, such as `forget` of a `removed` block.
- `_print_planned_changes` prints these lines.
- The count line and the apply gate (`require_allowed_counts`) do not change.
- The printed list is output of a command, so the change carries a spec delta for `tf-github-agent-guard`.

## Capabilities

- `tf-github-agent-guard`: ADDED requirement "Converge plan list labels only real imports".

## Impact

- `src/devops_cli/tf/converge.py`.
- Tests: `tests/tf/test_converge.py`.
- The change fits one pull request, with #9738 and #9748, which change the same files.

## Feasibility

- `git show origin/main:src/devops_cli/tf/converge.py` at c753ca1c1: line 201 counts `importing`, and lines 197-213 put each change in `details`. Lines 621-639 print a line for each address of `details`, with `import` as the fallback label at line 636.
- The new test `test_the_plan_list_labels_only_real_imports` fails on the code of `origin/main`: the list holds `import:` lines for the 2 `no-op` resources and the data source.

## Existing Tool Considered

`tofu show` prints the plan in its own text form. The review reads the short list of `devops tf converge` next to the counts and the SHA-256 of the saved plan. The list comes from the plan JSON that the command already parses. No tool gives this list. Build cost: about 30,000 tokens and 30 minutes elapsed.

Internal code that the change deletes: the fallback label `import` of `_print_planned_changes`, and its labels from the address lists `added`, `changed` and `destroyed`.
