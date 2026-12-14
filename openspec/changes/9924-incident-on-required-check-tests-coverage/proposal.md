# Proposal: #9924

## Why

#9924: the required check `Tests & Coverage` concluded `failure` on the push of `main` at `718615a8f`, so no pull request merges until a pull request makes the check pass, and the release pull request passes only when the push run of `main` passed (`.github/workflows/ci.yml:331`, job `main-tests`).
- The issue names the check, the commit and the timeline, and no test. `evaluate_required_check_triggers` writes the summary from the check name and its state, and `_render_incident_body` renders that summary, the details and the timeline (`src/devops_cli/roadmap/incident.py:468`, `src/devops_cli/roadmap/incident.py:613`).
- The check holds six test shards and the whole-tree coverage floor, so it fails on a failed test case, on a shard that ends at its step limit, or on the floor (`docs/SDLC.md:232`).
- The same tree passed this check on the pull request of `718615a8f`, because the required checks gate a merge (`CONTRIBUTING.md:125`). A failure that one run shows and another run of the same tree does not is a nondeterminism of the run, or a test that another merge brought into the tree.

## What Changes

- The first group reads the check log of the push run of `main` at `718615a8f`, and posts the run, the failing test id and the class of the cause in one comment on #9924.
- The second group writes the regression test in the module that the log names, and shows that it fails on the tree before the repair.
- The third group repairs the cause in the test module that the log names, so the test passes on every run.
- The fourth group runs the whole suite and the required check.

The change repairs a test and the check that runs it, and it records the rule of that repair in the capability `ci-red-check-repair`. It changes no command, option, message, manifest or service behavior that a consumer observes, and it fits one pull request.

## Capabilities

### New Capabilities

- `ci-red-check-repair`: how a red required check `Tests & Coverage` is repaired from the log of its push run, with the regression test that fails before the repair, and with the shards, the step limits and the coverage floor unchanged.

### Modified Capabilities

None.

## Impact

- `tests/`: the test module that the check log names, and the record `tests/module_durations.json` when the log names a shard that ended at its step limit.
- `.github/workflows/ci.yml`: no change. The plan reads its jobs, its shard command and its limits.
- `src/devops_cli/`: no change. A defect of the code that a test checks is its own item (see the Workflow follow-up of `tasks.md`).

## Feasibility

- The commit exists and is on `main`: `git log -1 --pretty='%h %s' 718615a8f` prints `718615a8f fix(k8s): stop the push of the ESO-owned roadmap Service key (#9919)`, and `git merge-base --is-ancestor 718615a8f HEAD` exits 0.
- The incident commit is 39 commits behind `main` at this plan: `git rev-list --count 718615a8f..HEAD` prints `39`. So the pull request of this change does not carry the failing tree, and its merge base gives no failing test to replay: task 2.2 proves the failure by repetition on the tree before the repair.
- The tree at `HEAD` passes the tests that read the table that `718615a8f` changed: `uv run pytest -n 2 -q tests/k8s` prints `2 failed, 1266 passed`, and the two failures are `tests/k8s/test_k8s_proxy_reachability.py`, which raises `OSError: No username set in the environment` from `getpass.getuser()` in `src/devops_cli/core/audit.py:44` on the host of this plan, and the same file prints `5 passed` under `USER=vscode LOGNAME=vscode uv run pytest -n 0 -q tests/k8s/test_k8s_proxy_reachability.py`. Those two failures are not the incident.
- The invariant tests that read the repository pass: `uv run pytest -n 2 -q tests/invariants tests/openspec` prints `302 passed`.
- The failing test is not in the issue and not in the tree: `_render_incident_body` renders the summary, the details and the timeline and no test name (`src/devops_cli/roadmap/incident.py:613`), and the tests that read what `718615a8f` changed pass at `HEAD` (the two runs above). The check log of the push run is the only source of the test id, and the implement job already hands the failed log of a failed check to the agent (`openspec/changes/archive/2026-10-29-2665-implement-job/proposal.md`, section "The failed log").
- A whole `uv run pytest` on the host of this plan is not a proof of the tree: the host has one CPU and `tests/module_durations.json` sums 3,306 seconds of test time. The plan does not claim a green tree, and task 4.1 runs the suite where it has the time of the CI runner.

## Existing Tool Considered

GitHub Agentic Workflows (`https://github.com/github/gh-aw`), license MIT, last activity 2026-12-14, verdict `partly` in the alternatives block of the issue. It starts an agent on a failed workflow on `main`, reads the failed jobs and logs, classifies the cause, and reports it in one issue. It does not change the failing test, it needs a GitHub Actions workflow, and this repository runs its jobs on Argo Workflows (ADR 0052). The alternatives block names what it lacks: a suggested fix that changes the failing test, the Argo Workflows engine, the release timeline and the incident class. The repair stays in this repository, where the check log, the test and the required check are. No internal code is deleted, because `devops gh run view --log-failed` already reads the failed log (`docs/commands/gh.md:706`).
