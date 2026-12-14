# Design

## Context

See `proposal.md` - Why.

- The required check `Tests & Coverage` is the job that waits for the six shards: the matrix job is `Tests & Coverage (shard <k> of 6)` (`.github/workflows/ci.yml:236`) and the join job is `Tests & Coverage` (`.github/workflows/ci.yml:331`). It fails when a shard did not succeed (`.github/workflows/ci.yml:358`), and it applies `fail_under = 85` of `pyproject.toml` to the lines and branches of the whole tree (`pyproject.toml:349`, `docs/SDLC.md:232`).
- A shard runs `make test SHARD=<k> SHARDS=6` (`.github/workflows/ci.yml:300`). The Makefile hands pytest the files that `python -m devops_cli.core.test_shards <k> 6` prints, and the split weighs each test file by its seconds in `tests/module_durations.json` (`Makefile:35`, `.github/workflows/test-durations.yml:3`).
- The record lags the tree: 21 of the 1,449 test files at `718615a8f` have no entry in `tests/module_durations.json`, among them `tests/roadmap/test_roadmap_alternatives_pod.py`, which `718615a8f` took from the merge before it. The split weighs such a file by its lines, and the slowest shard sets the time of the check.
- The incident body holds the check name, the commit and the timeline, and no test id (`src/devops_cli/roadmap/incident.py:468`, `src/devops_cli/roadmap/incident.py:613`).
- The implement job hands the failed log of a failed check to the agent, through `gh run view --log-failed` (`docs/commands/gh.md:706`, `openspec/changes/archive/2026-10-29-2665-implement-job/proposal.md`, section "The failed log").
- The Fail-to-Pass check runs only for a `fix(` title (`.github/workflows/fail-to-pass.yml:42`), and a fix that changes no source code passes it with no replay (`src/devops_cli/core/fail_to_pass.py:13`).
- `.data/*` is ignored (`.gitignore:74`), so a run of the suite keeps its JUnit and coverage files out of the commit.

## Goals / Non-Goals

Goals:
- Name the failing test of the check, and write it on #9924 before any edit.
- A regression test that fails before the repair and passes after it.
- A repair that makes the test pass on every run, with no retry, no skip and no raised threshold.

Non-Goals:
- No change of the behavior of `src/devops_cli/`. A defect of the code that a test checks gets its own item (see the Workflow follow-up of `tasks.md`).
- No new CI job, no new workflow step, no new dependency in `uv.lock`, and no raised step limit or `fail_under`.
- No change of a test that the check log does not name.

## Decisions

1. **The check log names the failing test.** The repair starts from the log of the push run of `main` at `718615a8f`, and from nothing else. The body of the incident holds no test id, so a plan that names a test without the log would guess.
2. **The run is the push run of `ci.yml` at `718615a8f`.** `devops gh run list --branch main --workflow ci.yml --limit 30 --json databaseId,headSha,conclusion` prints the run of that commit, and `devops gh run view <run_id> --log-failed` prints the failed jobs and steps. A `pull_request` run of the same commit is not the incident: the check failed on the push.
3. **One comment on #9924 records the run, the failing test id and the class of the cause**, before the repair. The reviewer reads the cause and the repair in the same place, and the comment is the proof that the repair answers the incident.
4. **The class of the cause selects the file set of the repair.** The check fails in three ways (`docs/SDLC.md:232`), and each one has its file set and its proof:
   - A shard log holds `FAILED <path>::<test>`. The repair is that test module. The proof is the test file alone.
   - A shard step ended at its limit of 17 minutes (`.github/workflows/ci.yml:296`, under a job limit of 20 minutes at `.github/workflows/ci.yml:241`), with no `FAILED` line. The repair is the record `tests/module_durations.json`, which the split reads, because a test file with no entry weighs its lines times the recorded seconds per line. The proof is `uv run --no-sync python -m devops_cli.core.test_shards <k> 6`, which prints the files of shard `k`.
   - `coverage report` failed `fail_under = 85` (`pyproject.toml:349`). The repair is the test module of the source file that the report names as uncovered. The proof is `uv run pytest --cov=src <that module>`.
5. **The regression test proves the failure by repetition on the tree before the repair**, with no worktree. The pull request's base is `main`, which is 39 commits ahead of the incident commit (`git rev-list --count 718615a8f..HEAD` prints `39`), and the tests that read what `718615a8f` changed pass on it, so the base gives no failing test to replay. Task 2.2 runs the new test 20 times before the repair, each with another order (`-p randomly`), and records the number of runs that fail.
6. **The repair keeps the observable behavior of the test.** The regression test asserts the same behavior that the failing test asserts, and the repair removes only the cause of the nondeterminism. A test that no longer checks the behavior would make the check green and the incident open.
7. **The change carries one delta**, for the new capability `ci-red-check-repair`: the log names the failing test, the regression test fails before the repair, the full suite passes and the check passes on the pull request. The repair changes a test and, for the class of a shard at its limit, the record of the split. Neither is a command, an option, a message, a manifest or a service behavior that a consumer observes, and the delta records the rule of the repair and not a change of the product.
8. **The title of the pull request is `fix(ci): ...`**, as the issue is. The Fail-to-Pass check runs for that title and passes with no replay, because the change touches no source code (`src/devops_cli/core/fail_to_pass.py:13`). The proof of the failure is the repetition of task 2.2, not the check.

## Rejected alternatives

- **Adopt GitHub Agentic Workflows (`github/gh-aw`) for the incident.** The tool starts an agent on a failed workflow on `main` and reports the root cause in one issue. It repairs no check, it needs a GitHub Actions workflow, and this repository runs its jobs on Argo Workflows (ADR 0052). `src/devops_cli/roadmap/incident.py:468` already files the issue that the tool would file, with the release timeline and the incident class that the tool lacks (the alternatives block of the issue, verdict `partly`).
- **Revert `718615a8f` to make the check green.** The pull request of that commit passed the same check, because the required checks gate a merge (`CONTRIBUTING.md:125`), so the commit is not the cause of the failure. A revert also puts back the row of `devops/roadmap-service-llm-key` that `k8s/README.md:519` names as owned by External Secrets, and it leaves the failing test in the tree.
- **Raise the step limit of a shard or the `fail_under` of the floor.** `AGENTS.md:11` forbids a lowered threshold unless the owner allows it, and the step limit of 17 minutes and the job limit of 20 minutes (`.github/workflows/ci.yml:296`, `.github/workflows/ci.yml:241`) keep the check short. A longer limit hides a slow suite and moves the red check to the next merge.
- **Retry the failing test with `pytest-rerunfailures`, or mark it `flaky`.** A retry hides the nondeterminism instead of removing it, and `uv.lock` holds no retry plugin: `git grep -c pytest-rerunfailures uv.lock` finds nothing. `docs/TESTING.md:80` refuses a test that skips on host state, and `@pytest.mark.skip` on the failing test is the same evasion.
- **Build a devops command that finds the failing test from a check.** `devops gh run view <run_id> --log-failed` already prints the failed steps (`docs/commands/gh.md:706`), and the implement job already hands that log to the agent. A second reader of the same log is a new surface for one incident.
- **Repair the code that the failing test checks, without the log.** A repair of `src/devops_cli/` that the log does not name changes behavior with no evidence of the defect, and it would need a fail-to-pass replay on the base. The tree at `HEAD` passes the tests that read the table that `718615a8f` changed: `uv run pytest -n 2 -q tests/k8s` prints `2 failed, 1266 passed`, and those two failures come from the missing user name of the host of this plan (`src/devops_cli/core/audit.py:44`), which the same file passes under `USER=vscode LOGNAME=vscode` (`5 passed`).

## Risks / Trade-offs

- [The log holds no `FAILED` line, because the shard ended at its limit] → The comment of task 1.2 records the class `shard-limit` with the step name, and task 3.1 repairs the record `tests/module_durations.json` instead of a test module.
- [The failure does not reproduce in one run, because it is a race] → Task 2.2 runs the regression test 20 times with another order each run and records the count of failures, so a race shows up in the record of the issue.
- [The repair makes the test pass by asserting less] → Decision 6 keeps the asserted behavior, and task 2.1 writes the assertion from the failing test of the log.
- [The first push run of `main` after the merge fails again] → The Workflow follow-up of `tasks.md` reads that run and posts its conclusion in one comment on #9924.

## Migration Plan

No migration. The change ships no runtime path, no option and no manifest. A revert of the pull request returns the test and the record to their state before it.

## Open Questions

- The id of the failing test, and the class of its cause. The check log answers both in task 1.2, before the first edit, and decision 4 names the file set of each class.
