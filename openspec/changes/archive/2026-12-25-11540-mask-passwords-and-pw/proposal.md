# Proposal: #11540

## Why

`redact_text` in `src/devops_cli/security/sanitizer.py` masks a value by the name before it. It does not read the plural `passwords` and the short form `pw`, so their values stay visible (#11540). It masks only the first item of a list, so a second password stays visible after `password` too.

## What Changes

- `passwords` and `pw` are credential words with the label `<masked-password>`.
- After a password word, each item of a list is masked, also when the items are on later lines.
- `tokens` and `secrets` stay out of the credential words, because the measurement below found no credential after them that no other rule masks.

## Capabilities

- Modified: `secret-masking` (three new requirements and two changed requirements).

## Impact

- Code: `src/devops_cli/security/sanitizer.py`
- Tests: `tests/security/test_secret_redaction.py`, `tests/security/test_redaction_properties.py`
- No option, setting, label or dependency changes. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- `redact_text` of `main` returns `{"a":"b","passwords":["S3cr3tPwX"]}` and `{"a":"b","pw":["S3cr3tPwX"]}` unchanged. It returns `{"password":["<masked-password>","An0therPw"]}` for a list of two passwords.
- A search of the 22,672 tracked text files counts each name that ends in the word and has a separator and a value on its line:

| Word | Before a value | In `tests/` | A credential | No credential |
| --- | --- | --- | --- | --- |
| `passwords` | 2 | 2 | 0 | 2: a list of calls and the start of a dictionary |
| `pw` | 15 | 8 | 2: test values | 13: calls and the vocabulary of a tokenizer (`5pw = 4916`) |
| `tokens` | 1,895 | 916 | 0 | 1,895: counts, such as `max_tokens: 4096`, lists of words and prose |
| `secrets` | 100 | 38 | 2: test URLs that the rule for a URL masks | 98: names of secrets, types and prose |

- With `tokens` as a credential word, the rule masks 84 lines of these files, and none holds a credential. With `secrets`, it masks 6 lines, and none holds a credential that `main` shows.
- With each item masked after each credential word, two more lines change: a list of command arguments after `secret` and a list of the names of keys after `qdrant-api-key`. No item of them is a credential, so the rule of this change reads password words only. #11642 adds a rule for the other words.
