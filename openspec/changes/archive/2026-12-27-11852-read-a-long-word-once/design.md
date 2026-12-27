# Design

## Decisions

- **A left bound in place of `\b`.** `\b` is true before and after each dot and hyphen, so the search started again at each part of a word and read the word to its end each time. The bound `(?<![a-zA-Z0-9_.-])` is true one time for a word.
- **A word needs one letter, digit or underscore before the last part.** With the bound alone the mask also took `..local` in `from ..local import x`, and the brain gate marks such a text as private. `[.-]*` before that character keeps the dots and hyphens in the match, so the match still starts at the start of the word.
- **The new mask hides each name that the old one hid.** A comparison of both expressions on 400,000 random texts of names, dots, hyphens, addresses and a letter outside ASCII found 6,171 texts where the new one hides more. It hides less only for `-.local` directly after a letter outside ASCII, which names no host.
- **The scrubber of Logfire keeps a value that one match covers from end to end.** A value that is only `.example.internal` was scrubbed before and stays now, as a value that is only `db.example.internal` did before.
- **The test reads no clock.** A word of 400 KB needs more than an hour with the old expression, so the limit of pytest-timeout ends the test.

## Rejected alternatives

- **A limit of 253 characters for the repeat.** The first part of a longer word stays in the text, and the time is still 253 times the length.
- **A limit for the length of the text.** The callers would then need a rule for the rest of the text.
