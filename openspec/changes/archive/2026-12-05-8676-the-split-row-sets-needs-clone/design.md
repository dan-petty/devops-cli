# Design

## Context

See `proposal.md` for the fault and its evidence. The due table is `DEFAULT_DUE_TABLE` (`src/devops_cli/roadmap/run.py:1415`), and the round of a lane gives the checkout to a row only when the row sets `needs_clone` (`src/devops_cli/roadmap/run.py:2315-2316`). The `split` row is the one row of 7 whose runner calls `_job_clone` and whose flag is false. The adapter's read is dead today: `run_split` declares `source: Path` (`src/devops_cli/roadmap/split/split.py:615`) and discards it (`src/devops_cli/roadmap/split/split.py:624` holds `_ = source`), and the CLI option `--source` of `devops roadmap split` (`src/devops_cli/commands/roadmap_jobs.py:376`) feeds it.

## Goals / Non-Goals

**Goals:**

- The `split` row declares the clone that its adapter reads, so the row of each repository succeeds and the cycle reports the result of its other rows.
- A test fails when any row whose runner calls `_job_clone` sets `needs_clone=False`, so the next row that reads a clone cannot repeat the fault.

**Non-Goals:**

- The unused input of the split: the `source` parameter of `run_split` and the `--source` option of `devops roadmap split` stay, and their removal is a follow-up of its own (see `tasks.md`, Workflow follow-up).
- No change of the interval, the due rule, the schedule or the lane of the `split` row.

## Decisions

- **The row sets `needs_clone=True`, and the adapter keeps its `_job_clone` call.** `src/devops_cli/roadmap/run.py:1408` changes from `needs_clone=False` to `needs_clone=True`. A row declares what its runner reads, and the round makes the clone of the lane for a row with the flag alone (`src/devops_cli/roadmap/run.py:2315-2316`). The row keeps `interval=timedelta(hours=6)` and `first_run_due=True` (`src/devops_cli/roadmap/run.py:1406,1409`), so neither its schedule nor its first round changes. After the change the lane `split` of a repository makes and updates the clone `lanes/split` (`lane_clone_dirname`, `src/devops_cli/roadmap/run.py:1478-1481`) before its round, as the lanes `refine`, `stage` and the other clone rows do.
- **The guard reads the runner of each row of the due table with `inspect` and `ast`.** A test over `DEFAULT_DUE_TABLE` parses `inspect.getsource(row.runner)`, collects each call whose function is the name `_job_clone`, and asserts `row.needs_clone` for each such row, with the name of the row in the message of the assertion. A probe of the plan run, which is the test without the assertion, prints `rows 18 mismatch ['split']`: 18 rows, and one row fails. It reads only the source of the module of the runner, opens no network and needs no fixture, so it runs in the offline suite.
- **The guard constrains one direction.** A row whose runner calls `_job_clone` must set the flag; a row that sets the flag and calls no `_job_clone` is admitted, because the row `alternatives` gives `clone_path` to `plan_alternatives` as an optional `source` (`src/devops_cli/roadmap/run.py:1086`). So the guard needs no change of the row `alternatives`, and the census shows it as no reader: 7 readers of 18 rows.
- **The guard reads `row.runner` with no unwrapping.** A probe of the plan run gives the `runner` of each of the 18 `JobRow(...)` calls of `src/devops_cli/roadmap/run.py:1268-1411` as a name of a module-level function, so `inspect.getsource` reads each one. A runner that is not a function, such as a `functools.partial` or a lambda, makes `inspect.getsource` raise and the test fail, which is the loud end that a table error needs.
- **The adapter case joins the test that already proves the clone error.** `tests/roadmap/test_roadmap_run_checkout.py:336-349` parametrizes `("metrics", run_metrics_adapter)` and `("refine", run_refine_adapter)` and asserts that the runner raises `GitOperationError` naming its row. The case `("split", _run_split_adapter)` proves the adapter side of the agreement with no new test. A probe of the plan run prints `GitOperationError | The roadmap split job reads its repository's clone and was given none: its row in the due table must set needs_clone.` for `_run_split_adapter(None, repo="o/r", clone_path=None)`.
- **The delta ADDS three requirements to `roadmap-service-lanes` and modifies no existing requirement.** That capability owns the clone of a lane and the rows that need files (`openspec/specs/roadmap-service-lanes/spec.md:45-54`), and its 11 requirements take the 3 additions to 14, below the limit of 80. An ADDED requirement never rewrites the text of a requirement that another change can modify at the same time.
- **No document changes.** `docs/CLUSTER.md:60` and `docs/roadmap/jobs.md` state no clone flag of any row: `grep -rn "needs_clone" docs/ src/devops_cli/ai/knowledge_base/` prints no line. The change alters no command, no option and no message, so no page needs `devops docs generate`.

## Rejected alternatives

- **Remove the clone read of the adapter, the second option of the issue.** `run_split` discards `source` (`src/devops_cli/roadmap/split/split.py:624`), so the removal would work at runtime. It also removes the `source: Path` parameter (`src/devops_cli/roadmap/split/split.py:615`), and the CLI option `--source` of `devops roadmap split` (`src/devops_cli/commands/roadmap_jobs.py:376`, its help at `src/devops_cli/lang/en/help.py:1984-1987`), which needs `devops docs generate` and a change of a documented command. The issue names the row flag first, and its acceptance test is written over the rows whose adapters call `_job_clone`. The dead input is a follow-up.
- **Let `_job_clone` return `None` when the Service gives no clone.** It hides a wrong row instead of naming it (`src/devops_cli/roadmap/run.py:850-857`), and a `None` that reached a clone row would fail later and further from the cause: `_run_open_adapter` calls `default_branch(source, ...)` on it (`src/devops_cli/roadmap/run.py:969-970`).
- **Add a second flag `reads_clone` to `JobRow` and set `needs_clone` from it.** `JobRow` already holds `needs_clone` (`src/devops_cli/roadmap/run.py:271`), and two flags can disagree in the same way that the row and its adapter disagree today. The guard proves the agreement with one flag and no second field.
- **Check the agreement in `JobRow.__post_init__` instead of a test.** The 18 `JobRow(...)` calls run at import of `src/devops_cli/roadmap/run.py:1268-1411`, so the check would read source and raise in the pod of the Service rather than in the checks of the pull request, and `JobRow` is a frozen dataclass that would then depend on `inspect` and `ast`.
- **Write an `ast-grep` rule instead of a test.** The rules live in `.ast-grep/rules` (`sgconfig.yml`), and a rule matches one syntax tree. It cannot resolve `row.runner` to the function that holds the call, so it cannot compare the flag of a row with the body of its runner.
- **MODIFY the requirement "Split row in due table and jobs schedule" of `roadmap-split`.** A MODIFIED block repeats the whole requirement (`openspec/specs/roadmap-split/spec.md:44-49`), and the clone of a row is the clone of its lane, which `roadmap-service-lanes` owns.

## Risks / Trade-offs

- **The split lane makes a clone that its runner does not read** → a fetch of the default branch for each repository every 6 hours. The row must declare what its adapter reads, and the removal of the unused input is a follow-up issue; the fetch is the price of the agreement until then.
- **The guard reads source text, so it sees a direct call only** → a runner that reached `_job_clone` through a helper would pass the guard with no flag. All 7 readers of the due table call it in their own body today (probe: 7 functions), and the docstring of the test states the limit, so a new helper is a visible change of the guard.
- **A row whose runner is not a function makes the guard fail** → the failure is the intended one: the test cannot prove the agreement, so it must not pass.

## Rollout

The Service reads the flag when it builds its lanes, so the next start of the Service after the release runs the `split` row with the clone of its lane. The first scheduled round of the row, and the first cycle after that start, then show the end of the `was given none` line in the log of each repository. The agent check of `tasks.md` confirms it in one comment on the item.
