# Design

## Decisions
- `task` is a title type and no commit type, so it stays out of `CONST_BRANCH_TYPES` and no branch or pull request has it.
- A declared task scope gives its `scope/*` label through the existing rule; an undeclared one gives none and intake names it.
- `type/task` is not offered to the intake model.

## Rejected alternatives
- A copy of the check in each lane: one predicate is easier to keep right.
- Task scopes that set no label: the owner chose the existing mechanism.
