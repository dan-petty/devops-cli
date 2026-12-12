# Proposal

## Why

`devops repos onboard` reports the last line of a failed `copier` run as its reason (#8949). copier 9.19.1 refreshes its cached `--mirror` clone with `git remote update --prune`, and git writes each fetched ref to stderr. copier does not catch the failed git call, so Python prints the plumbum `ProcessExecutionError` text, whose last line can be a ref such as `| * [new ref] refs/pull/180/merge`. The onboarding issue then names no failed command and no `error:` or `fatal:` line. The handler keeps only the message and writes no log, so the cause is lost. `devops roadmap explain` also gives the generic "not an item" text for the onboarding issue and for an issue whose author is in `roadmap.skip_authors`, and it names a missing Priority label that the issue has.

## What Changes

- `_render` selects each output line that starts with `error:` or `fatal:`, then the `Command line:` line, removes the plumbum `| ` indent, and cuts and masks the result. When no such line exists, it keeps the last line, as now.
- `BaselineUnreadableError` gains an `output` attribute with the full masked copier output. `read_baseline` logs that output once at WARNING from the logger `devops_cli.github.onboard.run`. `_render` writes no log.
- The comment on the last-line rule in `_render` changes to agree with the code.
- `store.py` gains one reason function beside `roadmap_issues`. It takes an issue record or None and returns the first reason that the issue is no item: the issue does not exist or is a pull request; its author is in `roadmap.skip_authors`; it is the onboarding issue; it has no Priority label.
- `messages.py` gains one message for each of the four reasons and loses `item_left_not_item`.
- `explain_item`, the stage selection, the implement selection and the two implement re-reads use the reason function. `explain` shows the issue title when the issue exists.
- The docstrings of `RoadmapStore.item`, `GitHubStore.item` and `Explanation` name the onboarding reason and the skipped-author reason.

The onboarding row text and the explain, stage and implement reason texts are observable to a person and an agent, so the change carries spec deltas for `repos-onboard/cli`, `repos-onboard/service`, `roadmap-explain`, `roadmap-stage/selection`, `roadmap-implement-job/selection` and `roadmap-implement-job/record`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `repos-onboard/cli`: the reason of a failed render names the failing line and the command, and no longer ends at a fetch ref line.
- `repos-onboard/service`: a failed render keeps the full masked copier output on the error and logs it once at WARNING.
- `roadmap-explain`: the verdicts name the reason that an issue is no item, and the heading holds the title when the issue exists.
- `roadmap-stage/selection`: a named issue that is no item gets the shared reason.
- `roadmap-implement-job/selection`: a named issue that is no item gets the shared reason.
- `roadmap-implement-job/record`: a re-read of an issue that is no item raises the shared reason.

## Impact

- Code: `src/devops_cli/github/onboard/baseline.py`, `src/devops_cli/github/onboard/run.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/stores/github_store.py`, `src/devops_cli/roadmap/explain.py`, `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/implement/implement.py`, `src/devops_cli/roadmap/implement/implement_report.py`, `src/devops_cli/roadmap/implement/implement_phases.py` and `src/devops_cli/lang/en/messages.py`.
- Tests: `tests/github/onboard/test_onboard_baseline.py`, `tests/roadmap/test_roadmap_explain.py`, `tests/roadmap/stage/test_roadmap_stage_selection.py` and `tests/roadmap/implement/test_roadmap_implement_selection.py`, with a re-read test in `tests/roadmap/implement/test_roadmap_implement_phases.py`.
- Documents: the generated command pages when `devops docs generate` changes them.
- No dependency, no manifest and no cluster change.

## Feasibility

- `python/copier.txt:11` pins `copier==9.19.1`, and the same file pins `plumbum==2.0.2`. The installed tool reports `copier 9.19.1`, and its virtualenv reports plumbum `2.0.2`.
- The installed copier source confirms the mechanism: `copier/_vcs.py:294` runs `git_with_mirror("remote", "update", "--prune")`; `copier/_cli.py:76-92` catches only `UserMessageError` and `UnsafeTemplateError`; `plumbum/commands/processes.py:215-235` builds the `ProcessExecutionError` text with `"\n              | "` and `"\nCommand line: | "`.
- `_render` at `src/devops_cli/github/onboard/baseline.py:306-324` keeps `lines[-1]`, and its comment at `:317` says that line names the error. `read_baseline` at `src/devops_cli/github/onboard/run.py:211-231` keeps only `exc.message`.
- `roadmap_issues` at `src/devops_cli/roadmap/stores/store.py:1511-1522` leaves out a pull request, an issue of an author in `roadmap.skip_authors`, and the onboarding issue. `is_onboarding_issue` at `:1523-1530` applies the start-of-body test.
- `explain_item` at `src/devops_cli/roadmap/explain.py:204-225` gives `item_left_not_item` and an empty title when `store.item` is None. The stage caller is `stage.py:676-685`, the implement caller is `implement.py:595-602`, and the two re-reads are `implement_report.py:145-150` and `implement_phases.py:338-342`.
- `messages.py:2917-2920` holds `item_left_not_item`, and `grep -rn "item_left_not_item" src/devops_cli` gives 6 matches: the definition and 5 uses.
- The external evidence in the issue, the edit history of dan-petty/dotfiles#27 and dan-petty/dreamscaper#40, is not in this checkout. The local code and the installed tool source confirm the mechanism, and the issue's observed row text has the plumbum form. The premise holds, so the change is feasible as written. This change fits one pull request.

## Existing Tool Considered

No open tool covers the need. The alternatives check of 2026-12-10 in the issue gives the verdict `none` and names no tool. The only related package is copier's Python API, `copier.run_copy`, which gives the exception object with `argv` and `stderr`. It is rejected because copier is a tool of the devtools image and not a dependency of devops-cli: `pyproject.toml` names no copier, and `python/copier.txt:11` is the image pin. The change uses Python `logging` and the existing roadmap filters, and adds no dependency.

The change builds one error-line selector and one reason helper: about 2,000 tokens to build, keep and fix, and about 2 hours. It deletes the last-line rule in `_render`, the `item_left_not_item` message and the five uses of that message.
