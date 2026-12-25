# Tasks

## 1. Each split part holds the type label of its title

Kind: behavior. Reads: `src/devops_cli/roadmap/split/split.py`, `src/devops_cli/roadmap/title_labels.py`, `src/devops_cli/roadmap/intake/intake.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/config/constants.py`, `tests/roadmap/split/test_roadmap_split.py`. Changes: `src/devops_cli/roadmap/split/split.py`, `tests/roadmap/split/test_roadmap_split.py`.

- [x] 1.1 Write the failing test `test_split_parts_hold_the_type_label_of_their_title` in `tests/roadmap/split/test_roadmap_split.py`. Seed one stalled item with `_seed_stalled(store, "feat(cli): typed split")`, answer a `SplitPlan` with two parts: `SplitPart(title="task(research): read the docs of X", body="Research Crit A.", criteria_ids=("Crit A",), task_groups=(), depends_on_parts=())` and `SplitPart(title="fix(cli): do y", body="Fix Crit B.", criteria_ids=("Crit B",), task_groups=(("src/y.py",),), depends_on_parts=())`, and call `run_split(store, repo=REPO, source=git_repo, model=model_fake, now=NOW)` without `plan_only`. Read each filed number from `res.entries[0].filed_numbers` with `store.item(number)`, then assert that the `task(research)` part holds `type/task` in its labels and `is_task` is true, that the `fix(cli)` part holds `type/bug` and `is_task` is false, and that both keep `status/new`, `priority/p2-medium`, `value/medium` and `effort/medium` in the labels and fields.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/split/test_roadmap_split.py` fails on the base for the two label assertions
- [x] 1.2 In `src/devops_cli/roadmap/split/split.py`, import `requested_labels` from `devops_cli.roadmap.title_labels`. In `_file_part` (lines 481-516), compute `type_label = requested_labels(part.title)[0]` before building the `IntakeDecision` and pass `labels=(type_label,) if type_label else ()` to that decision, so `apply_intake` includes the label in the `create_issue` request at `src/devops_cli/roadmap/intake/intake.py:1897-1907`. Add no scope label and no mapping in `split.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/split/test_roadmap_split.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/split/split.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/split/split.py tests/roadmap/split/test_roadmap_split.py`

## 2. Repository checks

Kind: other.

- [x] 2.1 Run the repository lint gate over the changed files and confirm no finding.
  - Verification: `$ make lint`
- [x] 2.2 Confirm that the change validates strictly.
  - Verification: `$ openspec validate 11403-give-each-split-part-the-type --strict`

## Workflow follow-up

- Archive the change after every task is ticked: `uv run devops openspec archive 11403-give-each-split-part-the-type`.
- Pending an agent: run `uv run pytest -n 4 tests/roadmap/split/test_roadmap_split.py` on the merged tree and post in one comment on #11403 the result of the split part type-label tests; the tests shall pass.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
