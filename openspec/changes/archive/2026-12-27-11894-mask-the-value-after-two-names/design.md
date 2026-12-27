# Design

## Decisions

- The rule reads a name by its credential word, an optional quote mark with backslashes before it, a separator and a character after it. It does not ask whether the rule for names can mask the value now. That rule reads one backslash, and a deep JSON document has more before its decode. It also reads no value that is masked, so a second run would change the text again.
- `==` is no separator, because a Base64 token can end in `Pw==`.

## Rejected alternatives

- Run the rule for names before the rule for a word with a space. The names run last so that the label of a known format stays, as in `API_KEY=<masked-openai-key>`.
- Keep the whole name. A token that ends in a credential word and has a colon after it, as in a log line, would be readable.
