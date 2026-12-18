# Design

## Decisions

The client raises `GitHubWorkflowNotFoundError` for a 404 of the run listing, before it has read a
run, and the stage job catches only that. Each other failed read, also a 404 of the jobs of a run,
stays a `ci_infra` failure.

## Rejected alternatives

- Read the workflow files of the repository first: one more request for each item, for the same answer.
