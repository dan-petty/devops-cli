# Design: #11465

## Context

The rules for the names `password`, `token`, `client_secret`, `aws_secret_access_key` and `api_key` run before the rule for names, because their labels are more exact. Each of them reads the characters of one format.

## Decisions

- **The format decides that a value is a credential, and the text decides where it ends.** Each rule keeps its first part as it is, and a common part reads the rest: `_QUOTED_REST` for a value in quote marks, `_BARE_REST` for other values and `_BEARER_REST` for a token after a word. So a text that a rule matched before still matches. The only exception has fewer than 8 characters before the name of another credential, and there the rule for names decides.
- **A mark that ends the name or opens the value of another credential closes nothing, and the rest of a value ends before the whole name.** The rule of the next credential reads the whole name, so a part of the name is not enough. A log can cut the closing mark of a value. The next mark can then open the value of the next credential, and that value must keep its own mask.
- **The end of a JSON string ends the reading of a value in `'`, at each depth.** An apostrophe in a later member of the document does not close the value. In a document inside a string, white space is an escape, so the check reads `\n` and `\t` too.
- **The rest of a value with no quote marks holds only characters of a token.** A bracket, `|`, `&`, `<`, `>` and a backtick separate a value from the text after it: the next parameter, a table cell, a tag, the arguments of a call. A reading up to the next space took the word of the next credential, such as `Basic`, and then no rule found that credential.
- **A bearer token needs a capital, a lower-case letter, and a digit, `+`, `~` or `=`.** With `/` in the set of characters, a path or two words such as `authentication/authorization` have the same characters as a token.

## Alternatives

- **Remove the older rules and keep only the rule for names.** The spec states the result of the older rules, such as `password=<masked-password>`, and the rule for names leaves some values that they mask.
- **Let an older rule match only a value that it reads whole, and leave the others to the rule for names.** That rule leaves a reference, a call and a sentence after a `token` word and a colon as written, so it masks less than the older rules do.

## Limits

- A value in quote marks with no closing mark ends at the first character that the format does not hold, because no text shows where it ends.
- When the marks of two values cross, as in `a="x, b='y" z'`, the first pair wins.
- The rule for names keeps its own reading of a value in quote marks. It also reads a cut value after `api_key`. In a document inside a string, it does not find the end of the string around a cut value in `'`.
- A value in `'` that holds a JSON document is masked to the end of the first string in it.
- A bearer token is not told from a path of 16 characters or more that holds a capital, a lower-case letter and a digit, such as `docs/OAuth2/Guide.md`.
- A value with no quote marks ends at a comma or a semicolon.
- With no quote marks, a value after `client_secret`, `aws_secret_access_key` or `api_key` ends at a bracket, `|`, `&`, `<`, `>` or a backtick, also when it holds that character. A mark such as `!` at its end stays.
- Text that touches a value with no quote marks is masked with it, such as `#section-2` or `?user=example` after a token in a URL.
- When a URL touches a token with no separator, the mask of the token takes the scheme of the URL. Then the rule for a URL does not find the rest.
- An apostrophe in the text after a JSON document, such as a document in a Markdown code span, can close a cut value in `'` inside it.
- When a value in `'` is the last part of a longer text in `'`, the two marks at its end have the form of the YAML apostrophe. The mask then continues to the next `'`.
- A bearer token of letters and `/` alone has the form of a path, so it stays.
