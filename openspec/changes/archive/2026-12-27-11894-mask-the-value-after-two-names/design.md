# Design

## Decisions

- The match ends before the word, and no list of names or options decides. So each name counts, such as `--db2-password` and `spring.datasource.password`.
- A word with a separator counts also inside another word, as in `DB_PASSWORD`. A word with a space counts only at the start of a word, because the rules read it only there.
- The rule does not ask whether another rule can mask the value now. The rule for names reads one backslash before a quote mark, and a deep JSON document has more before its decode.
- After a space, a value has 8 characters or more, the shortest value that a rule reads there.
- `==` is no separator, because a Base64 token can end in `Pw==`.

## Rejected alternatives

- Run the rule for names before the rule for a word with a space. The names run last so that the label of a known format stays, as in `API_KEY=<masked-openai-key>`.
- Keep the whole name, or a short text before the word. A token such as `Hunt3rSecret` that has a colon after it, as in a log line, would be readable.
- A pattern for the options that have a value after a space. The first version had one, and it did not read names with a digit, a capital or a dot.

## Known limit

In code syntax, `Bearer DB_PASSWORD=C:\new\value` keeps its value, as `DB_PASSWORD=C:\new\value` does. A second run masks it.
