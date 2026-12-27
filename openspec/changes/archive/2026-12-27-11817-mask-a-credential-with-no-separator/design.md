# Design

## Decisions

- The rule that ends a value gets the new case, and no second pass is added. The credential on the second line is then masked by the rules that read it in plain text.
- The names are the ones that a rule reads with a space: the rule for `Bearer`, the rule for `Basic`, and the rule for `token`, `bearer`, `secret`, `password` and `api_key`.
- The name counts only as a whole word, as in these rules. `mytoken x` ends no value.

## Rejected alternatives

- Keep #11894 for a later pull request. In 60,000 random texts, this change alone made 570 values readable that `main` masks.
- End a value before such a name only when no second name comes after it. A pattern for the second name must read each name that the mask reads. The first version did not, and a name such as `service.account.key1.secret` still showed its value.
