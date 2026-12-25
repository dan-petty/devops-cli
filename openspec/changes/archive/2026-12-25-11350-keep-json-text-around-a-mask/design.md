# Design: #11350 and #11397

## Context

`CONST_URL_CANDIDATE_RE` finds a URL as a scheme, `://` and all text up to the next white space or the next URL. In a JSON document, that text also holds the end of the string and, with no white space, the next items. `urlsplit` refuses a `]` that does not belong to an IPv6 address, and the mask then replaces all of the text.

The mask is a security control. A change of it must show no secret that the mask of `main` hides, and only then keep more text.

## Decisions

- **The first quote mark after the last `@` ends the URL.** A host has no quote mark. The mark counts with the backslashes before it, so a document inside a string stays valid. A mark with a word after it, or after its closing brackets, ends no string, and then the text is masked as before.
- **An end of a string before the last `@` changes nothing.** Such a mark can be a part of a password with a raw quote mark. The text after it can also hold a password that no rule reads, as in `{"urls":["http://example.com:11434"],"dsn":"ada:<password>@example.com"}`. So the text up to the last `@` is masked as before.
- **A credential name with a value that no rule masks changes nothing.** The rules for names leave a value of fewer than 8 characters, and a value in a document more than one string deep. The mask of `main` hides such a value when it comes after a URL with no white space, so `_UNMASKED_NAME_RE` looks for one in the text after the URL, with the masks of the rule for names in it. Then the whole text is masked as before. A name at the end of that text stays, because its value comes after the white space. The mask of `main` takes such a name, and then no rule reads the value.
- **`urlsplit` still finds the userinfo.** It gets the URL without the text after its string. The text that stays goes through all rules: the ones before the rule for a URL already read it, and the ones after it read it now.
- **The rule for `api_key` asks for a mark of either kind after the value, and removes only the kind that opened it.** With an optional mark, the rule would mask the first part of a value such as `'abcdefghijklmnop/xyz'` and leave the rest.

## Rejected alternatives

- **End the candidate at the first quote mark**, as `url_candidates` in `src/devops_cli/http/urls.py` does. The password in `http://user:a"b@example.com` then has no `@` after it, and the mask shows it.
- **Remove `"],` from the end of the candidate.** Compact JSON has more items in the same candidate, as in `{"urls":["http://user:pw@example.com:11434"],"n":1}`.
- **Use `_quoted`, the helper of the other rules, for `api_key`.** Its closing mark is optional, so it has the fault of the last decision.
- **One definition of the end of a value for all rules.** #11465 holds this change.

## Limits

- In JSON with no white space, an `@` in a later item, such as an e-mail address, or a credential name with a value such as `${NAME}` or `abc123` keeps the result of before: the text from the URL to the next white space is masked, and the document can be invalid.
- An item after a URL is now in the result. A secret in it that has no credential name and no known format, such as `"pin":"4711"`, was hidden only because the mask of the URL took it.
- A password can hold an `@` and, further on, a quote mark with a bracket or a comma after it. When a log cuts such a URL before its host, the text after that `@` looks like the host, and it stays. A URL without a bracket in it already had this limit.
- When `<masked-url>` replaces the whole text, it also takes a credential name at the end of the text, as before. The value after the white space then has no name, and it can stay.
