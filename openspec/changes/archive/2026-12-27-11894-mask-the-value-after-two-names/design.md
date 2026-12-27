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

## Known limits

A second run can mask more, and never showed more in 136,000 random texts. After the first run, the mask stands before the credential word, so another rule can read the word as a name of its own. In `secret DB_PASSWORD=>value`, the second run writes `password=` in the place of `PASSWORD=>`. In code syntax, the first run keeps a value that reads as code, as it does in `DB_PASSWORD=C:\new\value`, and the second run masks it.

In JSON text, a value takes a name on the next line that has a closing quote mark and no opening one, as in `api_key: ab12` before `TOKEN' => 'value'`. Then the second value stays readable. `main` has the same fault. It hides the value in `token app1.api_key: ab12` before that line, because it masks no value there, and this change shows it. Such a line is no valid JSON, code or header.
