# Design

## Decisions

- **The credential word is the end of the name.** The separator or the closing quote mark of the key must follow the word. So `DB_PASSWORD`, `PGPASSWORD` and `dbPassword` are credential names, and `max_tokens`, `password_file` and `secretName` are not. No list of prefixes is necessary.
- **The rule replaces the value only.** The rules for the bare words `password` and `token` keep their result, `password=<masked-password>`, because the spec states it.
- **The rule for names runs last.** The rules of known formats run first, so `GITHUB_TOKEN=<masked-github-token>` keeps the more exact label.
- **A value in quote marks ends at the mark that opened it.** The pattern reads an escaped mark as a part of the value, at two levels: a JSON string, and a JSON document inside a string. The end of the outer JSON string also ends the value, because a log can cut the inner document or the inner Python dictionary. A deeper level is not read: each level more makes the marks of the levels harder to tell apart, and a wrong end breaks the JSON text.
- **The group of the value is atomic, a mark has one backslash at most, and no check reads further than the value.** So the time of this rule grows with the length of the text and not faster, also for a text with many marks that have no end. A test masks a line of 400,000 characters for each kind of mark.
- **In JSON text, a bare value ends at the escape of a line break with white space, or a name and a separator, after it.** Without this end, a value took the name of the next line, and the credential after that name stayed. The rule for names and the rules for the words `password` and `token` use one definition, `_NEXT_LINE`.
- **A bare value takes no backslash of the text after it.** A quote mark and a line break have 1, 3, 7 or 15 backslashes at most in a document that is 1 to 4 strings deep. The value ends before the first of them, so each document stays valid.
- **A bare value after a key in quote marks gets the quote marks of the key.** A JSON number is such a value, and a mask with no quote marks is not JSON.
- **The exceptions name what a value is.** A reference, a number, a call and a name of a program each have a pattern. Each pattern allows only the characters that such a value has. The name of a Kubernetes Secret looks like a passphrase, so its place decides too: a `secret` or `key` word and a colon in a manifest, or the label of a metric.
- **A shell script has data syntax.** An unquoted word in it is a literal value, and a name has a `$`. The scanner of `src/devops_cli/ai/analyze/scanner.py` takes the list of code languages from the masker, so one list decides.
- **A word can start after `\n` in JSON text.** There a line break is a backslash and an `n`, and the `n` is no letter of the word after it. Each rule for a known format that looks for the start of a word uses `_at_word_start`. The Slack rule has its own check, because it also allows a `_` before the token. The rules that start with a credential word keep `\b`, because the rule for names reads these words after a line break. The check comes after the first characters of the pattern, because `re` finds a plain start fast. With the check first, a log line took twice the time.
- **`_mask_named_values` looks for a credential word and a separator first.** The pattern has many alternatives at its start, and this search costs much less. Most log lines hold no such name.
- **Basic authentication is decoded.** The word after "basic" is English in most texts. The rule asks for a printable user name and a colon in the decoded value.

## Rejected alternatives

- **Keep the second list and add the new names to both.** Two lists drift again.
- **Mask each value after a credential word, with exceptions only for a number, a variable and a path.** In the Python sources and scripts this changed 27 lines that hold no credential, for example the call `api_key=get_ai_api_key(settings)`, and it broke a scenario of the spec.
- **Use the entropy of the value.** detect-secrets does this, and it reported each of the 15 lines that only look like a credential.

## Limits

- In code syntax, an unquoted word of letters and an unquoted dotted name stay, because they can be names of the program.
- In a manifest, a passphrase of lower-case words with hyphens after a `secret` or `key` word and a colon stays, because it has the form of a resource name.
- A comma or a semicolon ends an unquoted value, and a value of fewer than 8 characters stays, as in the rules for the words `password` and `token` alone.
- A constant that holds the name of a Secret, such as `SSH_SECRET = "infra-ssh-key"`, is masked. The one-word label of a metric, such as `{secret="cloudflared"}`, is masked too.
- Only the first item of a list is masked.
- A sentence after a `token` or `key` word and a colon stays, also in JSON, because a schema or an error message has that form. So the passphrase in `{"secret_key": "correct horse battery"}` stays.
- In data syntax, a name that a program joins to a string with no space, such as `"client_secret="+clientSecret+"&page=2"`, is masked. In code syntax it stays.
- After a name with no quote marks, a value in quote marks stays when it starts as the text after a JSON string does: a comma, a colon or a closing bracket, and then a mark or a whole item of JSON, such as `,"` or `,5]`.
- An argument after a comma, such as `connect(user, secret="correct-horse-battery")`, stays when its value has the form of a resource name, because it looks like the label of a metric.
- In JSON text, a bare value can take the line break after it when the next line is empty or starts with `- `. A name with a tab (`\t`) between it and its separator is not read.
- A bare password that ends with a backslash can show its last backslashes before a quote mark.
- A bare value that looks like a call stays, such as `DB_PASSWORD=correcthorse(1987)`.
- A bare password that holds `\n`, `\r` or `\t` with a word and a separator after it ends before these characters, because JSON text has the same form. The part after them stays, and the part before them stays too when it has fewer than 8 characters.
- A value with spaces that a log cut before its closing quote mark is masked only after a key in quote marks. After another name, the rule reads only its first word.
- The rule does not read a Markdown name in a code span or in bold text with the value outside of it, such as `**Password:** value`.
- The rule does not read a shell value that joins two kinds of quote marks, such as `'a'"'"'b'`, to its end, and it does not read a value in `'\''` marks inside a longer string in `'`.
- The rule does not read a Python string with three `"` marks or with the letter `r` or `f` before it. After a name with no quote marks, it does not read a value with a space after its first quote mark.
- When a log cuts a value in `'` that holds `''` or `'\''`, and the value is inside a JSON string, the mask can take the end of that string. The value is masked, but the text is no longer JSON.
- Basic authentication with a user name that is not ASCII stays.
