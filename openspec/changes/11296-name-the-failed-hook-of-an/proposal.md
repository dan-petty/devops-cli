# Proposal

## Why

When the hooks fail after an agent run, the Job log line
`agent: the hooks of the stage pre-commit exited 1` (`agent_hooks_ran` at
`src/devops_cli/lang/en/messages.py:3746`, printed at `src/devops_cli/roadmap/phases/agent.py:353`)
does not name the hook that failed. The hook output goes only to the agent, so neither a person nor
the agent can find the cause of the 8 failed `pre-commit` runs in the 7-day Loki window that #11296
records. The repair request (`agent_repair_request` at `src/devops_cli/lang/en/messages.py:3752`)
also omits that the gate reads `.pre-commit-config.yaml` from the default branch and that
`git reset --hard` keeps a file that no commit holds. Issue #11296 asks for both corrections.

## What Changes

- The log line for a failed hook run lists each failed hook and its exit code from the
  `- hook id:` and `- exit code:` lines of the pre-commit output, in the form
  `agent: the hooks of the stage pre-commit exited 1: root-untracked-files (1)`. The line holds no
  other text of the output. A passing run writes the same line as before.
- The repair request states that the gate reads `.pre-commit-config.yaml` from the default branch,
  so an edit of that file in the checkout does not repair a failure. It also states that
  `git reset --hard` does not remove a file that no commit holds, names `root-untracked-files`, and
  tells the agent to remove such a file when a hook names it.
- The change alters the log message and the prompt, so it carries a spec delta for
  `roadmap-implement-job/agent`. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-job/agent`: four ADDED requirements. A failed hook run names each failed hook
  and its exit code; a passing run keeps its line; the repair request names the default branch
  configuration; the repair request names the untracked file cause.

## Impact

- `src/devops_cli/roadmap/phases/agent.py`, `src/devops_cli/lang/en/messages.py`.
- `tests/roadmap/phases/test_roadmap_phase_agent.py`.
- No dependency change. The parser reads the text output of the installed `pre-commit` 4.7.0.

## Feasibility

**Premise verdict:** holds

Confirmed in this checkout on 2026-12-24 (pre-commit 4.7.0, git 2.55.0):

- `agent_hooks_ran` at `src/devops_cli/lang/en/messages.py:3746` holds only `{stage}` and
  `{status}`. `_hooks_failure` at `src/devops_cli/roadmap/phases/agent.py:350-353` prints it and
  sends the output of the failed hook only to the agent.
- `agent_repair_request` at `src/devops_cli/lang/en/messages.py:3752-3755` says that a hook may
  have changed files and does not name the default branch configuration or an untracked file.
- `trusted_config` at `src/devops_cli/roadmap/phases/agent.py:314-323` writes
  `.pre-commit-config.yaml` from the default ref, and `_hooks_failure` at `:338` runs
  `git reset --hard HEAD` before the hooks. `.pre-commit-config.yaml:128-141` defines
  `root-untracked-files`, which runs `git ls-files --others --exclude-standard` on the checkout.
- A local pre-commit 4.7.0 run with one passing local hook and two failing local hooks prints
  `- hook id: hook-first`, `- exit code: 1`, `- hook id: hook-second`, `- exit code: 1`, and no
  such lines for the passed hook. The installed package writes these lines at
  `pre_commit/commands/run.py:218-224`.

Not confirmed: the Loki line counts of #11296 (this checkout has no cluster or Loki credential) and
the result of the post-release Loki read.

## Existing Tool Considered

The alternatives block of #11296 records verdict `none` with tool `none found`. `pre-commit run
--help` of version 4.7.0 has no JSON output option, and no maintained tool covers this log line.
The change adds a parser of about 25 lines and 3 tests, about 20 minutes to build, keep and fix;
it adds no dependency. Internal code deleted: none.
