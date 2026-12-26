# Design: #11791

## Decisions

- **Change the order, not each rule.** More than ten patterns read at most 15 backslashes. When the deepest document is masked first, those rules read a decoded text with few backslashes.
- **Correct `_VALUE_CHAR` too.** A value with fewer than 8 characters stays as it is at its own depth. The outer pass then read the backslashes after `TOKEN=` as a value and broke the JSON. The new pattern gives the same result as the old one for each text of up to 8 characters from a backslash, `a`, the two quote marks and a space.
