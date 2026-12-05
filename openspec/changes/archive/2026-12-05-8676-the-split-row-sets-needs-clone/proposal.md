# Proposal: #8676

## Why

The `split` row of the roadmap due table sets `needs_clone=False` (`src/devops_cli/roadmap/run.py:1408`), and its runner reads the job clone: `_run_split_adapter` calls `_job_clone("split", clone_path)` (`src/devops_cli/roadmap/run.py:909`). `_job_clone` raises `GitOperationError` when the Service gives no clone (`src/devops_cli/roadmap/run.py:850-857`), with the message "The roadmap {job} job reads its repository's clone and was given none: its row in the due table must set needs_clone." (`src/devops_cli/lang/en/messages.py:5442-5445`). So the row fails on each cycle of each of the 9 repositories of the Service, about 37 times in 6 hours per repository, and the failure stops the whole cycle of the repository, which hides the result of its other rows. The first line is at 08:23Z on 2026-12-05, after #8590 added the row; the schedule of #8647 runs the same row, so the failure also repeats on the schedule.

## What Changes

- `src/devops_cli/roadmap/run.py:1408`: the `split` row of `MODEL_ROWS` sets `needs_clone=True`, so the round of its lane makes the clone `lanes/split` and the adapter finds it. The row keeps its interval of 6 hours and its first run.
- `tests/roadmap/test_roadmap_run_checkout.py`: a test over `DEFAULT_DUE_TABLE` reads the source of the runner of each row with `inspect.getsource`, parses it with `ast`, and asserts that each row whose runner calls `_job_clone` sets `needs_clone=True`; the message of the assertion names the row. The `split` row fails this test on the current tree, so the test proves the fix.
- `tests/roadmap/test_roadmap_run_checkout.py`: the parametrized test that a clone-reading runner fails with no clone gains the case `("split", _run_split_adapter)`, so the error of the adapter is proven to name `split` and `needs_clone`.
- `tests/roadmap/split/test_roadmap_split.py`: the test of the `split` row asserts that its `needs_clone` is `True`.
- The delta of `roadmap-service-lanes` ADDS three requirements: the `split` row declares its clone; a row whose runner reads the job clone declares it; a runner that reads the clone fails with a typed error that names its row when the Service gives none.
- No document changes. `docs/CLUSTER.md:60` and `docs/roadmap/jobs.md` name no row's clone flag, and the change alters no command, option or message, so no page needs `devops docs generate`.
- The change fits one pull request.

The issue names the set as `JOB_ROWS`. This checkout holds the due table as `DEFAULT_DUE_TABLE` (`src/devops_cli/roadmap/run.py:1415`), the concatenation of `NO_MODEL_ROWS`, `INTAKE_ROWS` and `MODEL_ROWS`, and holds no symbol `JOB_ROWS` (`grep -rn "JOB_ROWS" src/ tests/` prints no line). The guard reads `DEFAULT_DUE_TABLE`, the due table that the issue also names.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-lanes`: ADDS "The split row declares its clone", "A row that reads the job clone declares it" and "A runner that reads the clone fails without one and names its row". The capability already owns the clone of a lane and the rows that need files (`openspec/specs/roadmap-service-lanes/spec.md:45-54`), and no other capability states which row declares a clone.

## Impact

- Code: `src/devops_cli/roadmap/run.py`, one boolean on one row.
- Tests: `tests/roadmap/test_roadmap_run_checkout.py` and `tests/roadmap/split/test_roadmap_split.py`.
- The Service: the lane `split` of each repository makes and updates the clone `lanes/split` in the first round of the row (`src/devops_cli/roadmap/run.py:2315-2316`), and the row no longer fails with `run_job_needs_clone`, so the cycle of the repository reports the result of its other rows.
- No dependency, no setting, no manifest and no document.

## Feasibility

The premise holds against this checkout at Python 3.14 and OpenSpec 2.3.0:

- The row is at `src/devops_cli/roadmap/run.py:1404-1410`: `name="split"`, `interval=timedelta(hours=6)`, `runner=_run_split_adapter`, `needs_clone=False`, `first_run_due=True`. The adapter is at lines 902-910 and holds `run_split(store, repo=repo, source=_job_clone("split", clone_path))` at line 909.
- `_job_clone` raises at `src/devops_cli/roadmap/run.py:853-856` with `MESSAGES.roadmap.run_job_needs_clone.format(job=job)`, the message at `src/devops_cli/lang/en/messages.py:5442-5445`. The `clone_path` reaches the runner from the round, which makes the checkout only for a row with the flag: `if row.needs_clone and clone_path is None: clone_path = ensure_checkout(...)` (`src/devops_cli/roadmap/run.py:2315-2316`), and a row without the flag records the failure as its own (`src/devops_cli/roadmap/run.py:2306-2311`, 2345-2348).
- The census of the set that the issue names, from a probe of the plan run over `src/devops_cli/roadmap/run.py` with `ast` (`python3 -c` reads each `JobRow` call and each function that calls `_job_clone`; output `18 7 ['split']`): the due table holds 18 rows, 7 of their runners call `_job_clone`, and exactly one of those 7 rows sets no flag, the row `split`. Each of the 6 other readers, `metrics`, `implement`, `stage`, `cleanup`, `open` and `refine`, sets `needs_clone=True`. The row `alternatives` sets the flag and passes `clone_path` to `plan_alternatives` with no `_job_clone` call (`src/devops_cli/roadmap/run.py:1086`), which the guard admits because the guard constrains a row that calls `_job_clone` alone. So the fix restricts no other row and removes none.
- The clone read of the adapter reaches no read today: `run_split` declares `source: Path` (`src/devops_cli/roadmap/split/split.py:615`) and discards it at `src/devops_cli/roadmap/split/split.py:624`, which holds `_ = source`. The CLI option `--source` of `devops roadmap split` (`src/devops_cli/commands/roadmap_jobs.py:376`) therefore reaches no read either. The proposed design of the issue states that "the split sizes its parts from the repository content"; that sentence is not true of this checkout. The fix that the issue names first, the row flag, is still the right change of this item: the row must declare what its adapter reads, and the removal of the unused input reaches a documented command option, which is a change of its own (see Workflow follow-up).
- Not checked, because it lives outside this checkout: the Service log of 2026-12-05 that the issue gives (9 repositories, about 37 lines in 6 hours), and the version `v0.295.0` of the Service in the cluster.

## Existing Tool Considered

The alternatives check of 2026-12-05 in the issue records the verdict `none` with no tool, and the gates of this repository cannot cover the need either. An `ast-grep` rule (`.ast-grep/rules/`, `sgconfig.yml`) matches one syntax tree and cannot follow the name of a runner to its function, so it cannot compare a flag of a row with a call inside another function. Ruff and mypy check no call across two functions. This change builds the guard with the standard library `inspect` and `ast` and with `pytest`, which the repository already uses, and adds one row flag and about 15 lines of test code. Written cost: about 2,000 tokens and about 20 minutes to build, and near zero to keep and fix, because the test reads one call name and one boolean. The change deletes no internal code; the unused `source` input of `run_split` and the `--source` option that feeds it are a follow-up, not a deletion of this change.
