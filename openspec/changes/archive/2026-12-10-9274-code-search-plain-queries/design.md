# Design

## Decisions

### A query keeps its words and drops every other character
`_plain` takes the words of the text with the pattern `[\w./-]+` of the standard library `re`. It removes the `-` at the start of each word and drops a word that is then empty. It also drops the words `AND`, `OR` and `NOT` in each case, because GitHub search reads them as operators. `NOT` excludes the next word, and a query with more than five operators gets the answer "Validation failed" (GitHub REST API docs, "Limitations on query length"). The docs do not say if the operators are case-sensitive. GitHub's legacy code search ignores each other character of its list, so the search reads the kept words as plain words. The form does not change when `_plain` runs again, which `merged_queries` does to each rule query through `_usable`. The form names what a query is, not the characters that GitHub refused in the last 7 days.

### The classifier gives GitHub's reason to every caller
`_reason` reads the `errors` attribute of gidgethub's `InvalidField` and `ValidationError` and adds each `message` that `str(error)` does not hold yet, quoted with `repr`, as gidgethub quotes the messages of a `ValidationError`. It bounds the reason at `CONST_MAX_ERROR_DETAIL_LENGTH` characters, as before. `_refused_error` and `_refused_identity_error` call it. A 422 of a write or of another read now also names GitHub's reason.

### The warning logs the message of the project error
`_ask` logs `type(exc).__name__` and `exc.message`. `DevOpsCLIError.__init__` masks the message with `mask_secrets`, and the classifier bounds each part of its message, so `_ask` adds no mask and no cut of its own. A cut in `_ask` at 256 characters would cut GitHub's reason off after a long request path.

## Rejected alternatives

- Replace only the characters `( ) < > { } [ ] = ! ~ | ,` (option A of the issue, as a list of refused characters). Rejected: about 23 of the 66 failing devops-cli items had no such character in a rule query (issue #9274, cause 1), so the 422 answers of their model queries can come from another character. GitHub's list of ignored characters also holds `; \ ' * ? # $ & + ^ @`, which the search reads as nothing, so to keep them gains no match.
- Drop each query that holds such a character (option B of the issue). Rejected: the issue counts the PromQL span as often the best query of an item, and this drops its metric name too.
- Read `exc.__cause__.errors` in `_ask` (named in the issue). Rejected: it couples the step to gidgethub, and the other callers of `_refused_error` keep the message `Validation Failed for 'q'` with no reason (`src/devops_cli/github/error_classifier.py`, `_refused_error`).
- Cut the logged text at `CONST_MAX_ERROR_DETAIL_LENGTH` in `_ask`. Rejected: `FailedRequest.__str__` alone can give 256 characters of path, so the cut can remove all of GitHub's reason.
