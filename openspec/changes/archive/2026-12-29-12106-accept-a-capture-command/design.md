# Design

## Decisions

- **Look at each word of the command, not at the whole text.** A shell reads a quoted text as one word. A word with a space is a text for the tool and no path of a file.
- **Let `shlex` find the operators.** With `punctuation_chars` it gives each redirect and pipe as a word of its own, and an operator in a quoted text stays in that text. So the pattern that removed the written file before the split goes away.
- **Keep the refusal of a path in any other word,** also with a leading `./` or in quotes, because such a command reads a test of the repository.
- **Rejected: remove the rule.** A plan that takes its sample from a test of the repository proves nothing about the output of the tool.

## Risks

- A script in one quoted text can open a file under `tests/`, and so can a command substitution in double quotes. The rule does not see this. The check of the plan by a model reads the line too.
