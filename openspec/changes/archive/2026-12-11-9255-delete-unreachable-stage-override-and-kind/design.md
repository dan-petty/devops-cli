# Design

## Decisions
- Keep the function name `_named_item`: it selects the one item of a stage Job. Only its docstring and its argument change.
- Delete the field `kind` of `FalsePremise` with the enum. With one member, the field tells nothing and nothing reads it.

## Rejected alternatives
- Keep `named` with a default of `False`: a parameter that no caller sets is the code that the issue asks to remove.
