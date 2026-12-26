# Design

## Context

`resolve_premise_rule` (`src/devops_cli/roadmap/steps/premise.py`) read the numbers of the section `### Dependencies` with a regular expression in the text of a person. `_remove_dependency_numbers` applied the same expression to the whole body, so its match went on into the job blocks.

## Decisions

### Delete the repair

A repair of the bounds would keep code that rewrites the text of a person for no effect. A test on `open_dependency` gives no reason for a completed dependency and for the own number, and a reason for an open issue. So the two rules and the repair go away.

### Use the reader of the other jobs

`body_dependencies` ends the section at a job block, reads a heading of each level, and leaves out a related issue, a parent and a sentence such as `#N waits for this item`. In the 326 newest issues it finds the same numbers as the regular expression in the 11 items with `### Dependencies`, and numbers in 11 more items with `## Dependencies`. No item of the 326 names a dependency that is closed as not planned.

## Rejected alternatives

- **Limit the repair to the text of a person.** The rewrite of the section stays, and it still has no effect on a later job.
- **Refuse no item for a dependency.** A dependency that is closed as not planned can mean that the item is not wanted. That needs a decision, and no later job asks for it.

## Risks / Trade-offs

- **The section keeps the number of a closed issue.** The readers of the section read the state of each issue, so the number holds nothing back.
- **An item that an earlier version refused keeps its verdict** until its text changes.
