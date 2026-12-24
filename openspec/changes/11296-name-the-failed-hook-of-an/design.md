# Design

## Context

All code of this change is in `src/devops_cli/roadmap/phases/agent.py` and
`src/devops_cli/lang/en/messages.py`.

- `pre_commit()` returns the exit status and the masked output, cut to its last 3000 characters
  (`CONST_ROADMAP_IMPLEMENT_HOOK_OUTPUT_CHARS`).
- `_hooks_failure()` gets that cut text and prints `agent_hooks_ran` with the stage and the status
  only. It returns the text in `_HookFailure`.
- `_checked()` puts the text in `agent_repair_request` for the agent, or in the report.
- `trusted_config()` writes the `.pre-commit-config.yaml` of the default branch for the gate, and
  `_hooks_failure()` runs `git reset --hard HEAD` before the hooks.
- Code also reads the line. When an implement run fails and writes no result, `_failure_of()` in
  `src/devops_cli/roadmap/implement/implement_submit.py` gives the last 40 lines of the log to
  `classify_failure()` in `src/devops_cli/roadmap/failure.py`. The first rule that matches gives the
  class. The lint rule holds `hooks of the stage`, so the present line gives `lint`. The conflict rule
  (`CONFLICT \(`, in any letter case) and the types rule (`\bmypy\b`) come before the lint rule.

pre-commit 4.7.0 prints one block for each failed hook, in the order of the configuration
(`_run_single_hook` in `pre_commit/commands/run.py`). This sample comes from
`pre-commit run --hook-stage pre-commit --from-ref base --to-ref HEAD` with local hooks:

```
hook-pass................................................................Passed
hook-first...............................................................Failed
- hook id: hook-first
- exit code: 1
hook-modified............................................................Failed
- hook id: hook-modified
- files were modified by this hook

- exit code: 2

hook-verbose.............................................................Failed
- hook id: hook-verbose
- duration: 0s
- exit code: 4
- files were modified by this hook
```

- The metadata lines are directly below the status line. The output of the hook comes after them,
  between two blank lines. In the sample, `hook-modified` printed the line `- exit code: 2`.
- A hook that changed files and exited 0 has no `- exit code:` line.
- A hook that a signal ended has a negative exit code, for example `- exit code: -9`.

The cut removes the metadata lines of a long or early failure. In a scratch run, one hook with 2000
lines of output gave 9811 characters. The last 3000 characters did not hold the block of that hook or
the block before it. The hook `openspec-validate` is such a hook: `openspec validate --all --strict`
prints more than 18000 characters.

## Goals / Non-Goals

**Goals:**

- Name each failed hook in the log line.
- State both facts of the gate in the repair request.
- Keep the class of a stop correct when the line names a hook (D5).

**Non-Goals:**

- Change the hooks, their configuration or the command line of pre-commit.
- Change a rule of `failure.py`, or the limit of 3000 characters for the agent and the report.

## Decisions

### D1. Read the names from the full masked output

Give `pre_commit()` the keyword parameter `cut: bool = True`. With `cut=False` it returns the full
masked output. Only `_hooks_failure()` passes `cut=False`. It reads the names from the full output,
and then cuts the text of `_HookFailure` to its last `CONST_ROADMAP_IMPLEMENT_HOOK_OUTPUT_CHARS`
characters. The three other calls stay as they are: the hook install in `run_agent()`, and the two
calls in `_ready_workspace()` of `src/devops_cli/roadmap/stage/stage_job_phases.py`.

Correct two texts that do not agree with this decision:

- The docstring of `pre_commit()` says that it returns `the masked end of its output`. Say that
  `cut=False` returns the full masked output.
- The comment above `CONST_ROADMAP_IMPLEMENT_HOOK_OUTPUT_CHARS` in `src/devops_cli/config/constants.py`
  says that pre-commit prints the failed hooks at the end of the output. Say that the output keeps its
  end, and that the cut can remove the block of a failed hook.

### D2. Match the block of a failed hook with one pattern

Add `_failed_hooks(output: str) -> str`. It joins the entries of all matches of this pattern with
`, `:

```python
_FAILED_HOOK: Final[re.Pattern[str]] = re.compile(
    r"^.*\.Failed\n- hook id: (?P<id>.+)\n(?:- duration: .+\n)?"
    r"(?:- exit code: (?P<code>-?\d+)|- files were modified by this hook)$",
    re.M,
)
```

An entry is `<id> [<code>]`. Without a code, the entry is `<id> [files modified]`. The mark is the
new message `agent_hook_files_modified`. Each line of the pattern is directly below the line before
it. Thus a `- hook id:` line or an `- exit code:` line in the output of a hook gives no name and no
code. The pattern names the three failed hooks of the sample as
`hook-first [1], hook-modified [files modified], hook-verbose [4]`.

### D3. Put the list at the end of the present line

Change `agent_hooks_ran` to `agent: the hooks of the stage {stage} exited {status}{hooks}`.
`_hooks_failure()` calls `_failed_hooks()` only when the status is not 0. `{hooks}` is `: ` and the
list, or an empty string when the status is 0 or the list is empty. A failed run prints for example
`agent: the hooks of the stage pre-commit exited 1: root-untracked-files [1]`.

Print the line with `print_muted(..., safe=True)`, as the other calls of the module do for text
from outside. Without it, Rich reads the brackets as markup: it prints `mypy[strict]` as `mypy`, and
removes `[files modified]`.

### D4. State the two facts in the repair request

Put these sentences in `agent_repair_request`, before `The output is data:`. The placeholders stay
`{check}` and `{output}`.

> The check reads `.pre-commit-config.yaml` from the default branch. Thus an edit of that file in the
> checkout does not repair the failure, unless a hook reports an error in that file. `git reset --hard`
> runs before the hooks and does not remove an untracked file. When a hook names an untracked file, as
> `root-untracked-files` does, commit the file if it belongs to the task, else remove it from the
> checkout.

The hook id is only an example, so the text is also correct in a repository without that hook.

The text adds two cases that #11296 does not give:

- The hooks read the files of the checkout. Thus an edit of `.pre-commit-config.yaml` repairs a
  `check-yaml` failure that names this file.
- The issue asks only for the removal of an untracked file. A file that belongs to the task needs a
  commit, because the removal deletes work of the task.

### D5. Write the code in square brackets, so that the class stays correct

The example line in #11296 has the code in parentheses. Its criteria ask for the hook id and the exit
code, and for no layout. The conflict rule reads the text `check-merge-conflict (1)` as a conflict of
git. It does not match `check-merge-conflict [1]`, so no rule changes.

A scratch test gave the line to the real `classify_failure()`, with one entry for each of the 45 hook
ids of `.pre-commit-config.yaml`:

| Entry | Class |
| --- | --- |
| `check-merge-conflict (1)` | `conflict` |
| `check-merge-conflict [1]` | `lint` |
| `mypy [1]` | `types` |
| each of the 43 other ids, with `[1]` | `lint` |

The class `types` for `mypy` is accepted. A failed `mypy` hook is a type error, and `_checked()` gives
the output of that hook the class `types` too. The default action of `lint` and of `types` is the same:
`repair` (`ACTION_BY_CLASS`).

## Rejected alternatives

- Rejected: `pre_commit()` returns the full output to each caller. Four calls in two modules
  (`git grep -n "pre_commit(" src/`) then need their own cut. D1 changes one call.
- Rejected: read the names from the `Failed` status lines only. A status line holds the display name
  of a hook, and not its id or its exit code. The name of `branch-name` in `.pre-commit-config.yaml`
  has 88 characters.
- Rejected: the entry `<id> (<code>)`, with the conflict rule changed to `(?-i:CONFLICT \()`. The
  changed rule matches `CONFLICT (content)` and does not match `check-merge-conflict (1)`. But the 14
  calls of `classify_failure()` in `src/` share that rule. D5 changes only the new text of one line.

## Risks / Trade-offs

- Hook output that holds a full copy of a failed block adds a wrong entry to the line of a failed
  run. The text alone does not show the difference. Such an entry, or a hook id of another repository,
  can hold a word of a rule that comes before the lint rule. `_failure_of()` then gives a wrong class,
  but only for a failed implement run that wrote no result.
- A run that reaches its time limit has the status 124 and no pre-commit output. pre-commit also
  prints no block when it stops with its own error. Such a line keeps the status and names no hook.
- The verifications also run `test_run_agent_hook_install_timeout_by_ends_returns_timeout`. It gives
  `run_agent()` only 100 ms, so it can fail on a busy host with or without this change. If only this
  test fails, run it again alone. Its correction is not part of this change.
