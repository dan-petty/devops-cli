# Design

## Decisions

- The rule that ends a value gets the new case, and no second pass is added. The credential on the second line is then masked by the rules that read it in plain text.
- The names are the ones that a rule reads with a space: the rule for `Bearer`, the rule for `Basic`, and the rule for `token`, `bearer`, `secret`, `password` and `api_key`.
- The name counts only as a whole word, as in these rules. `mytoken x` ends no value.

## Rejected alternatives

- End a value before each such name, also when a second name comes after it. In `secret DB_PASSWORD=<value>`, the rule for `secret` takes `DB_PASSWORD` as the value and leaves the real value readable. `main` has this fault in plain text. In JSON text after another credential, the first value took the word `secret`, so the line was masked. In 60,000 random texts, this alternative made 570 masked values readable.
