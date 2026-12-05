# Tasks

## 1. The guard and the split row (behavior)

- [x] 1.1 Add `test_each_row_that_reads_the_job_clone_declares_it` to `tests/roadmap/test_roadmap_run_checkout.py`. It reads each row of `DEFAULT_DUE_TABLE`, parses `inspect.getsource(row.runner)` with `ast`, and asserts `row.needs_clone` for each row whose runner holds a call to `_job_clone`, with the name of the row in the message of the assertion. Run it and confirm that it fails naming `split`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_checkout.py -k job_clone`
- [x] 1.2 Add `test_the_split_row_declares_the_clone_it_reads` to `tests/roadmap/split/test_roadmap_split.py`. It reads the row whose `name` is `split` from `DEFAULT_DUE_TABLE` and asserts that `needs_clone` is `True`. Run it and confirm that it fails on `needs_clone`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/split/test_roadmap_split.py -k declares_the_clone`
- [x] 1.3 Add the case `("split", _run_split_adapter)` to the parametrize of `test_a_job_that_reads_the_clone_fails_without_one_rather_than_reading_the_cwd` in `tests/roadmap/test_roadmap_run_checkout.py`, with `_run_split_adapter` imported from `devops_cli.roadmap.run`. Confirm that the case passes: the adapter reads the clone today, so this case proves the error side of the agreement.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_checkout.py -k without_one`
- [x] 1.4 Set `needs_clone=True` on the `split` row of `MODEL_ROWS` in `src/devops_cli/roadmap/run.py`, in place of `needs_clone=False`, and keep its interval of 6 hours and its first run. Confirm that the tests of 1.1 and 1.2 pass.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_checkout.py tests/roadmap/split/test_roadmap_split.py`

## 2. The due table and the lanes (integration check)

- [x] 2.1 Run the tests that read the due table, the lanes, the rows of the Service and the row counts, and confirm that none of them assumes that the `split` row reads no clone.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_due_table.py tests/roadmap/test_roadmap_run_lanes.py tests/roadmap/test_roadmap_run_service.py tests/telemetry/test_roadmap_row_seconds.py`
- [x] 2.2 Run the lint target of the repository and confirm that each check passes.
  Verification: `$ make lint`

## Workflow follow-up

- Archive the change as the last commit of the pull request that closes the issue: `uv run devops openspec archive 8676-the-split-row-sets-needs-clone`.
- The unused input of the split is a follow-up issue of its own: `run_split` takes `source: Path` (`src/devops_cli/roadmap/split/split.py:615`) and discards it (`src/devops_cli/roadmap/split/split.py:624`), and the option `--source` of `devops roadmap split` (`src/devops_cli/commands/roadmap_jobs.py:376`, its help at `src/devops_cli/lang/en/help.py:1984-1987`) feeds it. The removal of the parameter and of the option, with `devops docs generate`, changes a documented command and no row.
- Pending an agent: after the release that carries the fix (a release is a person step), run `uv run devops k8s logs -n devops --since 12h --limit 1 -q '{namespace="devops", container="service"} |= "was given none"'` and post in one comment on the item that the query returned no line, or the line that it returned. The schedule of the row runs every 6 hours, so a window of 12 hours holds a full cycle of each of the 9 repositories.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
