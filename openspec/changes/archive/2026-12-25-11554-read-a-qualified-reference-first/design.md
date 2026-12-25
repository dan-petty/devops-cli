# Design

## Decisions

- **One test of a reference.** `_quoted_titles` asks `_is_reference`, which `_sentence_blockers` uses for the blockers of the same text. So a word that names a blocker and a word that hides a title are the same word, for this repository and for another one.
- **`service.repos` has no effect on the title.** A list item that names `acme/other#9` gives no title, also when `service.repos` does not hold `acme/other`. The reference then names no blocker (#6519), and the title beside it is still the title of an issue of that repository.

## Rejected alternatives

- **Compare the title with the issues of the other repository.** The number already names the issue, and `title_dependencies` sends no request. A title that a person changed since then would fail the round, as it did for `#N` before the rule for `#N`.
