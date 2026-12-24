# Design

## Context

`pre_commit()` (`src/devops_cli/roadmap/phases/agent.py:293-310`) returns the exit status and the
masked tail of the output of `pre-commit`. `_hooks_failure()` (`agent.py:326-360`) prints
`agent_hooks_ran` with only `stage` and `status` (`agent.py:353`), then returns `_HookFailure` with
the output. `_checked()` puts that output in `agent_repair_request` (`agent.py:583`).

The message templates are at `src/devops_cli/lang/en/messages.py:3746` (`agent_hooks_ran`) and
`:3752-3755` (`agent_repair_request`). The gate runs `trusted_config()` (`agent.py:314-323`), which
reads `.pre-commit-config.yaml` from `request.default_ref`, and `_hooks_failure()` runs
`git reset --hard HEAD` at `agent.py:338`. The default branch configuration defines
`root-untracked-files` at `.pre-commit-config.yaml:128-141`, which reads
`git ls-files --others --exclude-standard` from the checkout.

Sample source: `uv run pre-commit run --hook-stage pre-commit --all-files` on a checkout whose
`.pre-commit-config.yaml` holds one passing local hook (`entry: "true"`) and two failing local
hooks `hook-first` and `hook-second` (`entry: "false"`) prints, with pre-commit 4.7.0:

```
hook-pass................................................................Passed
hook-first...............................................................Failed
- hook id: hook-first
- exit code: 1
hook-second..............................................................Failed
- hook id: hook-second
- exit code: 1
```

The installed package writes `- hook id:` before `- exit code:` in each failed hook block at
`pre_commit/commands/run.py:218-224`; it also writes `- hook id:` for a passed hook under
`--verbose`. The first test of group 1 of the tasks uses this sample.

## Goals / Non-Goals

**Goals:**

- Name each failed hook and its exit code in the existing agent log line when the hook output
  holds the matching `- hook id:` and `- exit code:` lines.
- Keep the passing log line byte for byte the same as now.
- State both gate facts in the repair request the agent receives.

**Non-Goals:**

- Change the hooks, the hook configuration, or the pre-commit command line.
- Parse hook output that holds no `- hook id:` and `- exit code:` pair into the log line.
- Change the failure classification or the log sent to the agent.

## Decisions

### D1. Pair `- hook id:` and `- exit code:` lines from the hook output

Add `_failed_hooks(output: str) -> tuple[tuple[str, int], ...]` to
`src/devops_cli/roadmap/phases/agent.py`. It scans `output.splitlines()` in order and holds at most
one pending hook id. Each stripped line that starts with `- hook id:` sets the pending hook id to
the remaining text. Each stripped line that starts with `- duration:` leaves the pending id in
place, because `pre-commit` writes `- duration:` between `- hook id:` and `- exit code:` when it
prints durations (`pre_commit/commands/run.py:218-224`). Each stripped line that starts with
`- exit code:` with a pending id parses the remaining text as an integer; when that succeeds, it
appends `(hook_id, code)`. It clears the pending id in every case, also when the integer parse
fails. Any other stripped line clears the pending id, because the metadata block holds only the
`- duration:` line between `- hook id:` and `- exit code:`.

Hook output cannot pair with a pending id. A hook that fails only because it modified files prints
`- hook id:` and `- files were modified by this hook`, with no `- exit code:` line
(`pre_commit/commands/run.py:215-227`). The `- files were modified by this hook` line or the
following empty line clears the pending id before the output of the hook starts. A line
`- exit code:` inside that output therefore gives no pair. A verbose passed hook also prints
`- hook id:` with no `- exit code:`, and its following `- duration:` line or the next hook line
clears or replaces the pending id. These cases match the issue definition, which takes names and
codes from the two lines of one failed hook block.

### D2. Put the hook list in a suffix of the existing message

Change `agent_hooks_ran` at `src/devops_cli/lang/en/messages.py:3746` to
`agent: the hooks of the stage {stage} exited {status}{hooks}`. In `_hooks_failure()`, build
`hooks` as the empty string when `_failed_hooks(output)` is empty, and otherwise as
`: <id> (<code>), ...`. The formatted line is then unchanged for a passing run, and a failed run
prints for example
`agent: the hooks of the stage pre-commit exited 1: root-untracked-files (1)`.

The exact format is the one the issue names, and the line contains no hook output other than the
hook id and the exit code.

### D3. Add the two gate facts to the repair request text

Change `agent_repair_request` at `src/devops_cli/lang/en/messages.py:3752-3755` to say that the
gate reads `.pre-commit-config.yaml` from the default branch, not from the checkout, so an edit of
that file does not repair a failure. It also says that `git reset --hard` does not remove a file
that no commit holds, and that the agent must remove such a file from the checkout when a hook
names it, in particular `root-untracked-files`. The placeholders stay `{check}` and `{output}`.

The text carries both facts in the one message that `_checked()` formats at `agent.py:583`, so
every repair round reaches the agent with them and no new call site is needed.

## Rejected alternatives

- Rejected: read hook names from the `...Failed` status lines instead of the `- hook id:` and
  `- exit code:` lines. The status line holds the display `name` of the hook, not its id, and no
  exit code; the issue names the id and code lines, and the sample at D1 shows both fields.
- Rejected: run `pre-commit` with `--verbose`. `pre_commit/commands/run.py:218-224` then prints
  `- hook id:` for passed hooks too, which enlarges the output sent to the agent; the existing
  command line at `agent.py:350-352` needs no change, because pairing with `- exit code:` already
  omits passed hooks.
- Rejected: add a second message template for a failed hook run. Two templates for one line can
  drift, and the passing text must stay equal to the current line; one template with an empty
  suffix keeps it exact.
- Rejected: add a `{default}` placeholder to name the exact default ref. `_checked()` receives
  `request.default_ref` (`agent.py:598`), but the requirement is that the file of the checkout is
  not read, and the static phrase "the default branch" names that rule for every repository; a
  placeholder adds a format argument and a new test value with no behavior change.

## Risks / Trade-offs

- A hook that fails only by modifying files has no `- exit code:` line, so the log line lists no
  hook for that case; the agent still gets the full output in the repair request. This follows the
  `- hook id:` and `- exit code:` definition in #11296.
- Hook output is data and can print lines that look like `- hook id:` or `- exit code:`. The parser
  clears a pending id at the first line outside the hook metadata block, so such output gives no
  wrong pair with a preceding modified-files hook. It limits a name to the rest of one stripped
  line and a code to an integer, and the log line keeps no other output text. The displayed name
  still comes from the default branch hook configuration in the normal case.

## Migration Plan

No migration. The change ships in one release with the next pull request.
