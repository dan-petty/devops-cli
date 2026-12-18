# Design

## Decisions
The expression is `asInt(lastRetry.exitCode) == 75 || lastRetry.message matches "exit code 75[)]$"`. The bracket class avoids a backslash in the YAML scalar. A main container also gives a message that ends in `(exit code 75)`, so the first term keeps its meaning.

## Rejected alternatives
- Exit 0 from `prepare` and replay the code in `main`, as `stage` does: it needs a state file and a `containerSet` in each template, and a template of one container has no such step (`k8s/devops/workflowtemplate-roadmap-alternatives.yaml:97`).
- Read only `lastRetry.status`: it holds `Error` for every failure, so it cannot tell exit 75 from exit 1 (node phase `Failed`, message `prepare: Error (exit code 75)`).
