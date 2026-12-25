# Design: #11397

## Context

The rule for `api_key` reads a value of 16 characters or more between two quote marks of any kind, and replaces the marks too. A log can cut a value before its closing mark. Then the mark after the value can be the end of the JSON string around it.

## Decisions

- **The rule asks for a mark of either kind after the value, and removes only the kind that opened it.** With an optional mark, the rule would mask the first part of a value such as `'abcdefghijklmnop/xyz'` and leave the rest.

## Rejected alternatives

- **Use `_quoted`, the helper of the other rules, for `api_key`.** Its closing mark is optional, so it has the fault of the decision above.
- **One definition of the end of a value for all rules.** #11465 holds this change.

## Limits

- A mark of the other kind inside a value ends the reading, as before. The text after the mark stays. #11465 holds this case.
