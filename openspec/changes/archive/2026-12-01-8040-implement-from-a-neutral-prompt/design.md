# Design

## Decisions

- One run, one module. `run_agent` serves implement and fix-checks. Each job builds only the text of its task.
- The agent commits. `publish` writes one commit of the bot from one patch, so the job builds no commit logic and validates no commit message. A `commit-msg` hook of the repository runs when the agent commits.
- The hooks come from the default branch. The final run uses `--config` with a copy in the scratch home of the agent, so an edit in the checkout turns no hook off; the check is advisory because the agent shell runs as the same user, and the pull request checks are the authority. The install passes no `-t`, so `default_install_hook_types` of the repository applies.
- Only the agent container installs hooks. git gives its token to a hook that it starts, so a process with the App key installs none.
- Plans are checked with `openspec validate` on a `git archive` export of the OpenSpec folder of the revision, and `## Dependencies` is read from `proposal.md`.
- A run with no commit, a failed hook or a conflict publishes nothing. A later run starts from the pushed branch.
- The check of the stage job stays as it is. #8039 changes it.

## Rejected alternatives

- Keep the step loop and add presets for more toolchains. `roadmap/toolchains.py` already held presets, and the build of #8021 still stopped as `plan_defect`.
- Keep the loopback broker so that the shell can call the model. No check of the Job runs a model command: `implement_broker.py` served `devops ai rag query` of the shell, which the neutral prompt does not name.
- `openspec validate --strict` for the selection. The plain form passed the same 26 of 26 changes, and strict refuses a long requirement text that a plain plan of another repository can hold.
- Push the commits of a stopped run. The old push of passed groups needed the step commits, which are gone, and a failed hook can mean a secret in a commit.
- Commit message checks of our own. The owner tracks `commitizen` in a separate issue, and a repository hook covers the rule.
