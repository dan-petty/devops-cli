# Design

## Decisions

- **The row `watch` holds the round.** It reads each open pull request of each repository with its checks every 5 minutes (`_OPEN_ROADMAP_PULLS_QUERY`), so the round needs no schedule and no token of its own.
- **An issue, and no Job.** The path from an issue to a merged fix exists, with its plan, its reviews and its limits. `roadmap.stage.filter` holds `type=bug`, and a `fix` title gives that type.
- **The age of the pull request is the clock.** GitHub holds it, so the round keeps no state. A failure also has to be 60 minutes old, so that `Rerun transient` can run the failed jobs again.
- **The marker names the pull request and the branch.** A new version on the same branch makes no second issue while one is open. Only an issue of the Service App counts, so a copied marker holds and closes nothing.
- **The body holds no log text.** It links the checks. The log of a check is text of other people, and the agent reads it with its own tools.

## Rejected alternatives

- **The fix-checks unit pushes to the Renovate branch.** `docs/SDLC.md` refuses it: GitHub merges that branch with no review, and #9464 lost its `fix(deps)` title and its `Closes` lines that way.
- **One caller workflow in each repository.** It needs a file in 9 repositories, and ADR 0063 lets devtools call no workflow of github-workflows.
- **An issue at the first failure.** It gives 40 issues for the 13 that need one.
- **A repair of `renovate-artifacts`.** It covers one check of one repository.

## Risks

- One cause can break several updates on one day, as on 2026-12-17 in devtools. The limit of 1 issue a day holds the others back until the first fix is on the default branch.
- An update that waits on a release of another project has no fix here. The issue then asks for a limit in the Renovate configuration with its reason.
