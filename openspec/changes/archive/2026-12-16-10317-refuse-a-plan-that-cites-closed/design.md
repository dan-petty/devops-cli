# Design

## Decisions

- **The check runs in `publish`.** `publish` holds the App key, so it can read GitHub. The agent phase holds no GitHub credential.
- **A statement next to the number accepts a closed item.** A plan can name history, such as `#10053 closed as not planned`. The words must be in the same clause as the number.
- **A completed issue is a fault only as a tracker.** A plan cites completed work as its base, such as `which #9034 added` in the plan of #10289. So the check reads only the forms `#N tracks`, `#N records the`, `tracked by #N` and `tracker #N`.
- **Only the proposal, the design and the tasks are read.** A MODIFIED requirement copies the base specification with its old references.

## Rejected alternatives

- **The snapshot of `prepare` as the source of the state.** `stage_github_snapshot.py` reads only the numbers that the body of the issue cites, and a plan cites more.
- **A refusal of each citation of a closed item.** It refuses a plan that names the completed work that it builds on.
