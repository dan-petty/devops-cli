# Design

## Decisions

- Ask for the word "job" at the parse. The fault is the reading of the sentence, and the pattern's own example states a "job duration".

## Rejected alternatives

- Read a 404 of `ci.yml` as "no such job": the check would still read a rule limit as a job limit, and in a repository with `ci.yml` it would look for a job that does not exist.
- Ask the planner model whether a sentence names a CI job: the check runs before the model call so that it costs none.
