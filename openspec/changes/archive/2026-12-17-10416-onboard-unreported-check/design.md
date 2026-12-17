# Design

## Decisions
- The rule reads the render, not a fixed table of names: a job of a rendered workflow gives the check name. So a later template check needs no code change.
- "Removed" has the meaning that row 9 already uses (#9161), through the same function. Row 10 reads it itself, so `--only 10` gives the same result.
- The rule changes the baseline source only. No source removes a check that the live ruleset, the repository file or a check run requires.
- This changes a recorded decision: the requirements that row 10 adds each required check of the baseline now have this one exception.

## Rejected alternatives
- Change `github/repository.yaml` only: the render of the template still requires the check, so the plan keeps it.
- Require only the checks that the newest check runs of the repository report: a new repository and a path-filtered workflow have no run of a check that they report later.
- Read every workflow of the default branch: it also has to resolve reusable workflows of other repositories, and the repository can name such a check in its own file.
- An answer of the template that turns its title check off: it needs a template release, and a repository on an older ref keeps the fault.
