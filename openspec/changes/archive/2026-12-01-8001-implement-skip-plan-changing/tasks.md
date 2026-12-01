# Tasks

## 1. The selection and the round

Kind: behavior.

- [x] 1.1 Write failing tests: the selection leaves out an item with a stage check-out, and the round
  creates no Job for an item that changed after its walk
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_selection.py tests/roadmap/implement/test_roadmap_implement_submit.py`
- [x] 1.2 Add the rule to the judge and judge each selected item again before the create
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_selection.py tests/roadmap/implement/test_roadmap_implement_submit.py`

## 2. The watch row

Kind: behavior.

- [x] 2.1 Write a failing test: the row leaves a plan draft that a Job took after it read the items
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_watch_row.py`
- [x] 2.2 Read the item again before the ready mark
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_watch_row.py`

## 3. The left-out Job

Kind: behavior.

- [x] 3.1 Write failing tests: `publish` records `skipped`, and the report counts no attempt, sets the
  Status back, and stops the item at the fourth such Job in a row
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_phases.py tests/roadmap/implement/test_roadmap_implement_submit.py`
- [x] 3.2 Record the result in `publish` and report it
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_phases.py tests/roadmap/implement/test_roadmap_implement_submit.py tests/roadmap/implement/test_roadmap_implement_record_readers.py`

## 4. The faked clock of the tests

Kind: other.

- [x] 4.1 Keep the waits of `subprocess` real in the fixture `clock`, with a contract test
  - Verification: `$ uv run devops ci test tests/core/test_clock_contract.py tests/roadmap/implement/test_roadmap_implement_deadline.py`

## 5. Documents

Kind: other.

- [x] 5.1 Describe the rules in `docs/CLUSTER.md` and `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run devops ci --check --only docs,openspec`

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
