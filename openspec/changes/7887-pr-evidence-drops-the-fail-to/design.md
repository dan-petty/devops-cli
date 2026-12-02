# Design

## Decisions

- **Name the check in `latest_run_of_each_check` with the keyword-only parameter `keep_passed`.**: The filter drops the passed run before the builder runs, and it keeps one run per check: `src/devops_cli/github/check_verdict.py:258:latest[check] = max(latest.get(check, when), when)`.
- **Drop only a skipped run of a named check, and only when a passed run of the same name and app exists.**: A skipped run judges no commit, and a newer failed, cancelled or pending run still wins, so the rule of #5383 stays for each other run.
- **Map a raw run to its bucket with the existing `_check_run_dict_to_item`, and add no second map.**: That function already maps a REST check run to an item with its bucket: `src/devops_cli/github/check_verdict.py:286:return [_check_run_dict_to_item(cr) for cr in latest_run_of_each_check(readable)], ""`.
- **Give `keep_passed` the default `()` on `read_check_runs` and `_fetch_check_runs_from_rest`.**: A call with no named check keeps the newest-run rule, so the watch rollup needs no edit: `src/devops_cli/roadmap/watch_row.py:269:kept = {run["index"] for run in latest_run_of_each_check(runs)}`.
- **Name the fail-to-pass check in `publish_pr_evidence` alone.**: Each other check keeps the newest run of #5383, and the roadmap rollup reads the same filter with no named check.
- **Keep the passed run in place of the skipped run, so the table row and the `Fail-to-pass run` line name the same run.**: The items hold one run per check, so the table and the counts agree: `src/devops_cli/github/pr_evidence.py:81:skipped = [item for item in items if item.bucket == CheckBucket.SKIPPING]`.
- **Leave `build_pr_evidence_comment` unchanged.**: It already writes the line from a passed item of the constant: `src/devops_cli/github/pr_evidence.py:80:lines += ["", f"Fail-to-pass run: {passed.link}"]`.
- **Leave `tests/support/github_repository.py` unchanged.**: The fake `gh pr checks` answer calls the filter with one argument, and the default keeps its answer: `tests/support/github_repository.py:1014:runs = latest_run_of_each_check(state.check_runs)`.
- **Rename the requirement `Only the latest run of each check counts` to `The latest run of each check counts, except a skipped run of a named check`, and modify it with all four of its scenarios and two more.**: The old name says that the latest run always counts, and the new rule keeps a passed run over a newer skipped run of a named check.
- **Change the filter that the open refactor #7499 names, and add no second filter.**: The filter is the code of the staged tree, and the sub-issue #7510 that would delete it is closed as not planned: `src/devops_cli/github/check_verdict.py:def latest_run_of_each_check`.
- **Build the change in the project's own code and adopt no tool.**: The alternatives check in the issue body gives the verdict of none, and no tool keeps the newest-run rule of #5383 for the other checks.

## Rejected alternatives

- **Select the run in `build_pr_evidence_comment`.**: The filter keeps one run per check, so the passed run is gone when the builder runs: `src/devops_cli/github/check_verdict.py:258:latest[check] = max(latest.get(check, when), when)`.
- **Keep a passed run over a newer skipped run for every check.**: It changes the rule of #5383 for the roadmap rollup: `src/devops_cli/roadmap/watch_row.py:269:kept = {run["index"] for run in latest_run_of_each_check(runs)}`.
- **Keep the skipped row and give the passed run as a second value.**: The items hold one run per check, and `src/devops_cli/github/check_verdict.py:class PRCheckItem` holds no run time, so a second row breaks the table and the counts.
- **Give `read_check_runs` a required positional argument for the named checks.**: Each caller would need an edit for no behavior change: `tests/support/github_repository.py:1014:runs = latest_run_of_each_check(state.check_runs)` calls the filter with one argument.
- **Add a helper that maps a raw run's conclusion and status to a bucket.**: The module already maps a run to its bucket: `src/devops_cli/github/check_verdict.py:286:return [_check_run_dict_to_item(cr) for cr in latest_run_of_each_check(readable)], ""`.

## Unchanged references

- `src/devops_cli/roadmap/watch_row.py` (import): It calls `latest_run_of_each_check` with one argument, and the default `()` keeps its answer.
- `tests/support/github_repository.py` (import): It calls `latest_run_of_each_check` with one argument, and the default `()` keeps its answer.
- `openspec/specs/pr-merge-readiness/spec.md` (requirement name): The archive writes the rename and the modified text from the spec delta, and no task group edits the living spec.
