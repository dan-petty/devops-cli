# Tasks

## Criteria

- A plan with 1 import (`no-op` and `importing`), 2 `no-op` resources and 1 data source `read` prints exactly 1 line, `import: <address of the import>`.
- An import with the action `update` prints 1 line that names the import and the update.
- A change with the action `forget` prints 1 line, `forget: <address of the change>`.
- The number of printed lines that name an import is equal to `PlanCounts.imports` in both tests.
- The labels `create`, `update`, `destroy` and `replace` do not change, and `tests/tf/test_converge.py` passes.

## 1. The plan list labels only real imports

Kind: behavior.

- [x] 1.1 Add the failing test `test_the_plan_list_labels_only_real_imports` to `tests/tf/test_converge.py`. It runs `devops tf converge` on the private root with the two plans of the criteria. It reads the plan list from the output. Add `test_the_plan_list_keeps_the_labels_of_each_action`, which gives `planned_change_labels` a plan with each action, `forget` too. Add `imported` to the expected counts of `test_counts_parser_reads_imports_adds_changes_and_destroys`.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/tf/test_converge.py`
- [x] 1.2 Add `imported` to `PlanCounts` and `actions` to `PlannedChange`, and fill them in `parse_plan_counts`. Add `planned_change_labels`, and make `_print_planned_changes` print its lines.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/tf/test_converge.py`

## Workflow follow-up (after the merge)

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
