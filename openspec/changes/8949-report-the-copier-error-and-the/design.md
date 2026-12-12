# Design

## Context

See `proposal.md` (Why) for the failure and its evidence. The current code has two separate causes of a wrong reason:

- `_render` (`src/devops_cli/github/onboard/baseline.py:306-324`) keeps `lines[-1]` of the masked copier output and raises `BaselineUnreadableError` with a message cut to `CONST_MAX_ERROR_DETAIL_LENGTH`. The error class (`:54-69`) holds only the message, the person step and the agent step. `read_baseline` (`src/devops_cli/github/onboard/run.py:211-231`) catches the error and keeps `exc.message`; it writes no log.
- `roadmap_issues` (`src/devops_cli/roadmap/stores/store.py:1511-1525`) leaves out a pull request, an issue of an author in `roadmap.skip_authors`, and the onboarding issue. `explain_item` (`src/devops_cli/roadmap/explain.py:204-225`), the stage selection (`stage.py:676-685`), the implement selection (`implement.py:595-602`) and the two implement re-reads (`implement_report.py:145-150`, `implement_phases.py:338-342`) turn every `None` from `store.item` into `item_left_not_item`. The message at `src/devops_cli/lang/en/messages.py:2917-2920` names three old reasons and no onboarding or skipped-author reason.

The issue reports the onboarding row text and the explain output as data. The external repository evidence is not in this checkout; the installed copier 9.19.1 and plumbum 2.0.2 source, and the local code paths above, confirm the mechanism.

## Goals / Non-Goals

**Goals:**

- The onboarding reason names the `error:` or `fatal:` line and the failed `Command line:` before the cut, with no plumbum `| ` indent.
- The full masked copier output survives on the error, and the layer that handles the error logs it once at WARNING.
- The explain, stage and implement verdicts, and the two implement re-reads, name the actual reason that an issue is no item, in one stable order.
- The explain heading holds the issue title whenever the issue exists.

**Non-Goals:**

- Reading the copier Python API, or adding copier or plumbum as a dependency.
- Writing the full traceback into the onboarding issue body.
- A new roadmap filter, a new setting, or a change to which issues are Items.
- A change to the onboarding issue body format, the row order or the Service body writes.

## Decisions

### 1. Select the failure lines in `_render` with one pure helper

`_render` masks the stderr, else the stdout (`result.stderr or result.stdout`, as the code reads it now), once, then calls a module-level helper that returns the detail text. The helper:

1. Splits the masked text into lines.
2. Removes the plumbum prefix from each line: leading whitespace, an optional `Stdout:` or `Stderr:` label, then `| `. For the `Command line:` line, it keeps the label and removes the `| ` after it. The result is `error: ...`, `fatal: ...` or `Command line: git remote update --prune`.
3. Takes each line that starts with `error:` or `fatal:`, then each line that starts with `Command line:`.
4. Joins the selected lines with one space. When no line is selected, it keeps the last cleaned line, as the current code keeps the last line.
5. Cuts the result to `CONST_MAX_ERROR_DETAIL_LENGTH` and masks it again after the join.

The error line comes first so the cut keeps it. The command line follows so the reason still names the failed command when it fits. The helper is pure and sits beside `_render`, because only that module reads it. The comment at `baseline.py:317` changes to name the error and command lines and the last-line fallback.

Rejected: keep the last line. The observed row text `| * [new ref] refs/pull/180/merge` is a fetch ref, not the error. Rejected: select only the `error:` line. The reason would lose the failed command, which the issue asks for. Rejected: write the full traceback into the issue body. It is long and changes on each run, and the round rewrites the issue body each time the report text differs.

### 2. Carry the full output on the error and log at the handler

`BaselineUnreadableError.__init__` gains `output: str = ""` after the existing keyword-only fields and stores it. `_render` passes the full masked output. The message keeps the cut detail, so the onboarding row stays short.

`run.py` gains `import logging`, a module-level `logger = logging.getLogger(__name__)`, and one branch in `read_baseline`:

```python
except BaselineUnreadableError as exc:
    if exc.output:
        logger.warning(
            "The copier render of %s at %s failed: %s",
            ctx.repo,
            template,
            exc.output,
            exc_info=True,
        )
    self.baseline_error = exc.message
    ...
```

The logger name is `devops_cli.github.onboard.run`, which is the layer that handles the error. `_render` writes no log. The `exc_info=True` keeps the caught error in the record, as `CONTRIBUTING.md:37` requires. The full output is in the record message, not cut.

Rejected: log in `_render` and then raise. `CONTRIBUTING.md:38` says one failure gives one record at the layer that handles the error; a log in `_render` would either be the only record before the handler or make the handler log again. Rejected: put the output in `details`. The base class cuts string detail values to `CONST_MAX_ERROR_DETAIL_LENGTH` (`src/devops_cli/exceptions/base.py:50-64`), so the full output would be lost.

### 3. Add one reason function and four messages

`store.py` gains `no_item_reason(issue: IssueRecord | None) -> str` beside `roadmap_issues`. It applies the same tests in the same order as the listing:

```python
def no_item_reason(issue: IssueRecord | None) -> str:
    texts = MESSAGES.roadmap
    if issue is None or issue.pull_request:
        return texts.item_left_missing
    if issue.author_login in frozenset(load_settings().roadmap.skip_authors):
        return texts.item_left_skipped_author
    if is_onboarding_issue(issue):
        return texts.item_left_onboarding
    return texts.item_left_no_priority
```

The order is the order of `roadmap_issues`: a pull request or a missing issue, then the skipped author, then the onboarding issue, then the missing Priority. The function reuses the existing filters and adds none.

`messages.py` replaces `item_left_not_item` with four messages:

```python
item_left_missing: str = (
    "It is not an item of the roadmap: the issue does not exist or is a pull request."
)
item_left_skipped_author: str = (
    "It is not an item of the roadmap: its author is in `roadmap.skip_authors`."
)
item_left_onboarding: str = (
    "It is the onboarding status record of the Service. The onboard row closes it when no row "
    "needs an action and no person step or agent step is open."
)
item_left_no_priority: str = "It is not an item of the roadmap: it has no Priority label."
```

The onboarding text names the close rule of `_run_with_workdir` (`src/devops_cli/github/onboard/service_onboard.py:357-358`), which calls `_close_onboarding_issue` (`:311-331`) only when no row needs an action and no person step or agent step is open, so the reader learns why the issue exists and when it goes away.

Rejected: add "or is the onboarding issue" to the one text. The reader still cannot tell which filter applies, and the skipped-author reason would stay hidden.

### 4. Use the reason at the five callers and show the title

- `explain_item`: when `store.item(number)` is None, read `store.issue(number)` once, give `no_item_reason(issue)` to all three verdicts, and set `Explanation.title` to `issue.title` when the issue exists. A closed item keeps `item_left_closed`. A missing issue or a pull request has no title.
- Stage `_named_item`: when `store.item(number)` is None, read `store.issue(number)` and use `no_item_reason` for the `LeftOut` text.
- Implement `_named`: when `store.item(number, fresh=True)` is None, read `store.issue(number, fresh=True)` and use `no_item_reason`.
- `RunReport.fresh` and `implement_phases._fresh`: when `store.item(number)` is None, read `store.issue(number)` and raise `RoadmapImplementError(no_item_reason(issue))`.

`store.issue` returns None for a pull request or a missing issue, so the first reason stays accurate. The extra read happens only on the `None` path; the normal item path does not change.

### 5. Update the three docstrings

- `RoadmapStore.item` (`store.py:1643-1646`) and `GitHubStore.item` (`github_store.py:1141-1143`) name the onboarding issue and the skipped author among the cases that give None.
- `Explanation` (`explain.py:72-74`) says the title is empty only when the issue does not exist or is a pull request.

### 6. Tests and fixtures

- `tests/github/onboard/test_onboard_baseline.py` gains a direct `_render` test that monkeypatches `run_subprocess` with a failed plumbum text, and an `onboard_repository` test that overrides the copier process answer and captures `caplog`. The second test uses `serve_template(onboard_github.processes, fails=True)` or a custom `ProcessFake` answer; the fake matches the last registered answer first (`tests/support/fakes/process.py:524-528`).
- `tests/roadmap/test_roadmap_explain.py` gains an onboarding issue test and a skipped-author test. The skipped-author test sets `roadmap.skip_authors` with the `config` fixture and seeds `author_login`.
- `tests/roadmap/stage/test_roadmap_stage_selection.py` and `tests/roadmap/implement/test_roadmap_implement_selection.py` gain an onboarding issue test that seeds the marker body and a Priority label.
- `tests/roadmap/implement/test_roadmap_implement_phases.py` gains a re-read test for `_fresh` or `RunReport.fresh` with an onboarding issue.

## Risks / Trade-offs

- **A failure with no `error:`, `fatal:` or `Command line:` line keeps the last line, which can still be a ref.** → This is the documented fallback and matches the current behavior; the full output is in the WARNING record, so the cause is not lost.
- **The error line is long and the cut drops the command.** → The error line is first, so the cut keeps the cause; the command is in the full output record and in the command line when it fits.
- **A skipped author is also the onboarding author.** → The skipped-author reason comes first, because it is the first filter in `roadmap_issues`; the reader learns the first filter that applies.
- **The explain command makes one extra `store.issue` read for a non-item.** → The read happens only on the `None` path, and it is one read that the issue asks for to get the title.
- **The logger warning is large.** → The record is at WARNING and holds the full masked output, as the issue asks; the cut text stays on the onboarding row.

## Rejected alternatives

- **Log in `_render` and then raise.** `CONTRIBUTING.md:38` requires one record at the layer that handles the error. A log in `_render` would be a record before the handler, and the handler would either log again or drop the cause. The chosen layer is `read_baseline`.
- **Keep the last line as the reason.** The issue's observed row text `| * [new ref] refs/pull/180/merge` is a fetch ref, and `copier/_vcs.py:294` shows the `git remote update --prune` that writes it. The last line does not name the failure.
- **Add "or is the onboarding issue" to `item_left_not_item`.** The issue's problem statement names two distinct filters, `roadmap.skip_authors` and `is_onboarding_issue` (`store.py:1511-1525` and `:1542-1547`), and a merged text would still not tell the reader which one applies.
- **Call `copier.run_copy` to read `ProcessExecutionError.stderr`.** `pyproject.toml` names no copier, and `python/copier.txt:11` is the devtools image pin. The call would add a dependency for a tool that the image supplies.
- **Write the full traceback into the issue body.** The text is long and changes on each run, and the round rewrites the issue body each time the report text differs (`src/devops_cli/github/onboard/service_onboard.py:305-307`). The WARNING record keeps the full output instead.
