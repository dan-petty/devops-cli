# Design

## Decisions
- Fetch the agent clone's branch commits as pure git objects into a fresh isolated repository with `HOME`/`XDG_CONFIG_HOME` isolated and `credential.helper=` cleared, so no agent-written hook or `.git/config` executes with the App token.
- Run one bounded `git fetch origin` and `git rebase origin/<default>` in `publish_branch`, aborting and raising `PublishRefusedError` if rebasing hits a new conflict.
- Push with `--force-with-lease` (no recorded SHA pin); map stale/rejected push failures to `HeadMovedError` and `FailureClass.HEAD_MOVED`.
- Keep `publish_patch` intact for the other three split parts (`#11063`, `#11064`, `#11065`).

## Rejected alternatives
- Run `git push` directly inside the agent clone: exposes the App token to hooks/config written by pull request code during tier 1.
- Pin `--force-with-lease` to a SHA recorded by `prepare`: causes false refusals when the branch moves during the job.
