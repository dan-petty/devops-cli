# Proposal

## Why

When the hooks fail after an agent run, the Job log holds only
`agent: the hooks of the stage pre-commit exited 1`. The line names no hook, so a person cannot find
the cause of the failed runs that #11296 records. The repair request also does not tell the agent two
facts of the gate. The gate reads `.pre-commit-config.yaml` from the default branch, and
`git reset --hard` does not remove an untracked file. Issue #11296 asks for both corrections.

## What Changes

- The line of a failed hook run names each failed hook with its exit code, for example
  `agent: the hooks of the stage pre-commit exited 1: root-untracked-files [1]`. A hook that failed
  only because it changed files has a mark in place of the exit code, for example
  `ruff-format [files modified]`. The names come from the full output, before the cut to 3000
  characters. The line of a passing run names no hook.
- The code is in square brackets, because the failure classifier reads `check-merge-conflict (1)` as a
  conflict of git. The rules of the classifier stay as they are.
- The repair request states the two facts. When a hook names an untracked file, the agent commits the
  file if it belongs to the task, else it removes the file.
- The log line and the prompt are observable, so the change has a spec delta. It fits one pull
  request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-job/agent`: five ADDED requirements, three for the log line and two for the repair
  request.

## Impact

- `src/devops_cli/roadmap/phases/agent.py`, `src/devops_cli/lang/en/messages.py`.
- `src/devops_cli/config/constants.py`: one comment, and no value.
- `tests/roadmap/phases/test_roadmap_phase_agent.py`.
- No dependency change.

## Feasibility

**Premise verdict:** holds

Confirmed on 2026-12-24 with pre-commit 4.7.0:

- `agent_hooks_ran` in `src/devops_cli/lang/en/messages.py` holds only `{stage}` and `{status}`.
  `agent_repair_request` names no default branch and no untracked file.
- Loki holds 130 lines of the stage `pre-commit` for 7 days and all repositories, and none names a hook.
  The container `agent` of the fix-checks Jobs wrote 61 lines, and 16 of them have the status 1. The
  container `main` of the implement Workflows wrote 69 lines, and each has the status 0.
- `classify_failure()` gives the present line the class `lint`, and the line with
  `check-merge-conflict (1)` the class `conflict`. Design D5 gives the table.
- A scratch copy of the default branch with D1, D2 and D3 of the design ran the real pre-commit. The
  line named each of the six failed hooks. One hook printed 2000 lines, one only changed files, and
  one ended by a signal. The same output cut to 3000 characters did not name the first two hooks.

## Existing Tool Considered

The alternatives block of #11296 records the verdict `none`. `pre-commit run --help` of version 4.7.0
shows no machine-readable output.

The change adds about 30 lines of code and 4 tests. It costs about 2,000 tokens to write and about 10
minutes. Most of that time is runs of the test file, and one run took 142 seconds on a busy host.
Internal code deleted: none.
