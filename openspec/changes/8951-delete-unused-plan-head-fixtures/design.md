# Design

## Decisions

### Delete, do not rewrite, the fixtures

No test reads the heads, so a placeholder for the name would keep 40 unread files.

### Keep the rule AW-J6

The row names where devops-cli applies a rule. With no reader of the heads, no place applies it, and the rule stays in the guideline.

## Rejected alternatives

- A row that points to the guideline. Rejected: the table names where devops-cli applies a rule, not the rule.
- A new check for the node name. Rejected by #6495.
