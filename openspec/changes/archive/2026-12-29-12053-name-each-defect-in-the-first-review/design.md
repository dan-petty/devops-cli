# Design

## Decisions

- **The two runs are one reviewer.** Two reviews are posted, as before, so the readers of the verdict file, the labels and the grades do not change. `_joined` takes the strongest verdict.
- **The evidence takes turns between the runs.** The limit of 10 places then cuts the last places of each run and not one full run.
- **A finding with no place becomes one line of the evidence.** Without this rule the confirm run decides only the places of the other run, and the finding is lost.
- **A discard with no place in the diff counts as needs fix before the join.** Without this rule it would use a place of the other run and close the pull request.

## Rejected alternatives

- **Change only the prompt.** It finds 2.3 of 16 defects in the trial, because the reviewer cannot read a caller.
- **Three runs.** The third run adds 0.7 defects for $0.044 more, with 6 and not 4 false findings.

## Risks

- **More rounds for small defects.** The two runs report more small defects, and the confirm run keeps 39 of 54. The rounds in the 7 days after the release show whether this is a problem.
