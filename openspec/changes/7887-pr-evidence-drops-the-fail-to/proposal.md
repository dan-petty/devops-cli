# Proposal

## Why

The command `devops pr evidence` leaves out the `Fail-to-pass run` line of a defect pull request after an edit of the body alone. The edit starts the replay workflow, its job condition skips the job, and the newer skipped run replaces the passed run of the same head commit in the latest-run filter. The comment then finds no passed run (#7887).

## What Changes

- `latest_run_of_each_check` takes the keyword-only `keep_passed` and drops a newer skipped run of a named check when a passed run of the same name and app exists.
- `_fetch_check_runs_from_rest` and `read_check_runs` pass `keep_passed` with the default `()`, so a call that names no check keeps the newest-run rule of #5383.
- `publish_pr_evidence` names `CONST_FAIL_TO_PASS_CHECK_NAME`, so the comment gives the `Fail-to-pass run` line of the run that judged the head commit.
- Each check that the caller does not name keeps the newest run, whatever its conclusion.
- The spec delta adds `The evidence links the run that judged the head commit` to `pull-request-evidence`, and renames and modifies `Only the latest run of each check counts` in `pr-merge-readiness`.
- New tests cover the named check in the filter, the comment after a body edit, a newer failed run, and an unnamed check.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `pull-request-evidence`: The evidence links the run that judged the head commit
- `pr-merge-readiness`: The latest run of each check counts, except a skipped run of a named check

## Impact

- Code: `src/devops_cli/github/check_verdict.py`, `src/devops_cli/github/pr_evidence.py`
- Tests: `tests/github/test_pr_check_verdict.py`, `tests/github/test_pr_evidence.py`

## Feasibility

- The probe gives the filter and its definition, word for word: "`latest_run_of_each_check` is defined at `src/devops_cli/github/check_verdict.py:243:def latest_run_of_each_check(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:`".
- The staged tree defines the filter at `src/devops_cli/github/check_verdict.py:def latest_run_of_each_check` and the builder at `src/devops_cli/github/pr_evidence.py:def build_pr_evidence_comment`.
- The probe gives the comment builder and its definition, word for word: "`build_pr_evidence_comment` is defined at `src/devops_cli/github/pr_evidence.py:47:def build_pr_evidence_comment(`".
- The probe names the support module that calls the filter, word for word: "These test modules name `latest_run_of_each_check`: `tests/support/github_repository.py`." That module calls the filter with one argument: `tests/support/github_repository.py:1014:runs = latest_run_of_each_check(state.check_runs)`.
- The probe names the test module of the comment, word for word: "These test modules name `build_pr_evidence_comment`: `tests/github/test_pr_evidence.py`." It holds `tests/github/test_pr_evidence.py:93:def test_a_fix_links_its_passing_fail_to_pass_run() -> None:` and `tests/github/test_pr_evidence.py:151:def _check_run(name: str, conclusion: str, number: int = 1) -> dict[str, Any]:`.
- The filter keeps the newest run of each check by time: `src/devops_cli/github/check_verdict.py:258:latest[check] = max(latest.get(check, when), when)`.
- The time of a run is its start, else its end: `src/devops_cli/github/check_verdict.py:239:stamp = run.get("started_at") or run.get("completed_at")`.
- A check is the name of a run and the id of its app: `src/devops_cli/github/check_verdict.py:234:return str(run.get("name") or ""), app.get("id") if isinstance(app, dict) else None`.
- The REST read maps each raw run to an item with the existing classifier: `src/devops_cli/github/check_verdict.py:286:return [_check_run_dict_to_item(cr) for cr in latest_run_of_each_check(readable)], ""`.
- The evidence reads the head with no named check: `src/devops_cli/github/pr_evidence.py:113:summary = read_check_runs(owner, name, sha, session=session)`.
- The builder takes the line from a passed item of the constant: `src/devops_cli/github/pr_evidence.py:73:if item.name == CONST_FAIL_TO_PASS_CHECK_NAME` and `src/devops_cli/github/pr_evidence.py:80:lines += ["", f"Fail-to-pass run: {passed.link}"]`.
- The builder gives a line for each skipped item: `src/devops_cli/github/pr_evidence.py:81:skipped = [item for item in items if item.bucket == CheckBucket.SKIPPING]`.
- The staged constant that the evidence names holds one value: `src/devops_cli/config/constants.py:5248:CONST_FAIL_TO_PASS_CHECK_NAME: Final[str] = "Fail-to-Pass Check"`.
- The premise holds at the staged commit: the filter keeps the newer skipped run alone, so the builder finds no passed item and writes no `Fail-to-pass run` line.
- The plan names one check in `keep_passed`, `Fail-to-Pass Check`, and the staged constant holds that one value, so the guard covers one member.
- The rollup of the watch row calls the filter with one argument: `src/devops_cli/roadmap/watch_row.py:269:kept = {run["index"] for run in latest_run_of_each_check(runs)}`.
- The staged test of the filter is `tests/github/test_pr_check_verdict.py:403:def test_only_the_latest_run_of_each_check_counts(` and its helper is `tests/github/test_pr_check_verdict.py:344:def _run(`.
- The open refactor #7499 names `latest_run_of_each_check` and splits into sub-issues, and the sub-issue #7510 that would delete the filter is closed as not planned, so this plan changes the filter that the staged tree holds.
- `publish_pr_evidence` needs a client of the GitHub service and a network as preconditions of its call; the test gives the session the fake API edge through `github_api`, and the fake answers with no network.
- `read_check_runs` needs a client of the GitHub service as a precondition of its call, and a network when the caller gives no session; `publish_pr_evidence` passes its session, and the test fakes the HTTP edge.
- `latest_run_of_each_check`, `build_pr_evidence_comment` and `_check_run_dict_to_item` need no checkout, no client and no network.
- The plan adds no program: each verify runs `uv run devops ci test <module>`, which runs `pytest` from the runner image, and the image holds `uv`, `devops` and `pytest`. A failed step is the class `test` with the action `repair`.
- The pod sets `readOnlyRootFilesystem: true`, `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ALL` and `seccompProfile: RuntimeDefault`, and no check of this plan needs a capability that these settings remove.
- The first checks against the real system are `uv run devops ci test tests/github/test_pr_check_verdict.py` and `uv run devops ci test tests/github/test_pr_evidence.py`.
- Then `uv run devops pr evidence <number>` on a pull request whose head holds a passed replay run and a newer skipped run of it; that call needs a network and a client of the GitHub service.

## Existing Tool Considered

No open tool selects the latest passed run of one check over a newer skipped run of it, and the alternatives check in the issue body gives the verdict of none. The change stays in the project's own check-run filter: one keyword-only parameter and one call site, about 15k tokens to build, keep and fix, and about 4 hours of elapsed time.

## Dependencies

None.
