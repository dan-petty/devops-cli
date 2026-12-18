# Design

## Decisions

Catch only the 404 of the run listing. Each other failed read stays a `ci_infra` failure.

## Rejected alternatives

- Read the workflow files of the repository first: one more request for each item, for the same answer.
