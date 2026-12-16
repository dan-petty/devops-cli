# Design

## Decisions

- One hook, `vale-test`, is the definition for a commit, for CI and for the branch gate.
- The pattern of the hook is `^(\.vale/|\.vale\.ini$)`. The fixtures of the run-in heading depend on
  `.vale.ini`: without its `TokenIgnores` line, 6 of the 14 cases fail.
- CI runs the hook in the `OpenSpec` job, which runs in the devtools image that holds `vale`. The
  step runs `git diff --quiet HEAD^1 HEAD -- .vale .vale.ini`, and runs the hook with `--all-files`
  when that command does not exit 0. For a pull request, `HEAD` is the merge commit and `HEAD^1` is
  the base. For a push of `main`, `HEAD^1` is the commit before it. A checkout of 2 commits holds
  both.
- pre-commit gives a hook no deleted file. So `--from-ref HEAD^1 --to-ref HEAD` skips a change that
  only deletes a rule, and `vale test .vale` then exits 2 on the merged tree.
- The commit hook does not find a deletion. pre-commit has no file trigger for one, and
  `always_run` runs the hook on each commit.
- The step adds `safe.directory`, as `.github/workflows/design-tokens.yml` does for its `git`
  commands: in a container job, the checkout belongs to another user.
- The branch gate needs no new step. Its group `rest` runs each hook of the stage `manual` that no
  other group names (`hooks.py` of `k8s/devops/configmap-branch-gate.yaml`), so it runs
  `vale-test`.

## Rejected alternatives

- Run the hook in `Static Analysis` with `make lint`, and add `vale` to its
  `devtools-commands` step: `make lint` gives `--all-files`, so each pull request would run the
  fixtures (`Makefile:20`).
- Give the `OpenSpec` checkout the full history and pass `--from-ref origin/main`: the step needs
  only the first parent, and a full fetch costs each run of a required job.
- `--from-ref HEAD^1 --to-ref HEAD` with no `git diff` condition: a change that only deletes a rule
  gives `(no files to check) Skipped`.
- A `git diff` condition with `vale test .vale` as its command: it is a second definition of the
  check, which can differ from the hook.
- A step of its own in `k8s/devops/workflowtemplate-branch-gate.yaml`, with `vale-test` in
  `CI_SKIPPED`: the group `rest` already runs the hook with no new step.
