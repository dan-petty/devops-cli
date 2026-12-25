# Design: #11540

## Context

`_NAMED_VALUE_RE` finds a credential name, its separator and one value. `_NAME_END_RE` is a fast check before it, `_CREDENTIAL_NAME` finds the name of the next credential in a value, and `_UNMASKED_NAME_RE` finds a value that the mask of a URL must keep hidden. A word that is missing in one of the four keeps a value visible.

## Decisions

- **The measurement decides the words.** `passwords` and `pw` stand before passwords, and `tokens` and `secrets` stand before counts and names (see `proposal.md`).
- **`pw` counts only as a word of its own.** One Base64 value of about 500 with one `=` at its end ends in `pw=`, and the vocabulary of a tokenizer holds `5pw` and `zpw`.
- **A second pattern finds a list, and the rule for one value decides for each item.** `_mask_password_list` reads the name with each item, so a number, `null`, a reference and a cut item have one rule. A property test compares each item of a list with the same value alone.
- **The items of a list can be on later lines.** `json.dumps` with `indent` writes them so. The bracket that opens the list stands on the line of the name.
- **After `passwords` and `pw`, the name of the next credential is no value.** In `passwords: {db_password: value}`, a mask of the text `{db_password:` hides the name, and then no rule reads the value that `main` masks. For the other words the rule does not change, because a password can end with such a word.
- **After a URL, a list counts as masked only when each item is.** A short second item stays hidden, as a short single value does.

## Rejected alternatives

- **Parse the text as JSON and write it again.** `redact_text` also receives cut logs, YAML and prose, and `json.dumps` changes the form of the text.
- **Read each item of a list after each credential word.** Two lines of the repository change, and no item of them is a credential: `secret = ["api", "-X", "PUT", ...]` in `tests/github/test_github_rate_limiter.py` and `"llm/qdrant-api-key": ["api-key", "read-only-api-key"]` in `tests/k8s/test_cluster_secret_push.py`.
- **Search the list pattern in each text with a credential name.** The time of all rules on the tracked files grew from 71.8 to 94.1 seconds. With the check `_LIST_START_RE` before it, and with password words only, the time grows from 67.9 to 68.9 seconds.

## Limits

- A YAML list with `-` on later lines, and an object or a list inside a password list, keep the rules for one line.
- An item of fewer than 8 characters stays visible, as one value does.
- `pw` at the end of a longer word in lower case, such as `dbpw`, is no credential word.
- In a list with no quote marks after `password`, `passwd` or `pwd`, the older rule takes the bracket with the first item, so the items after it stay visible.
- A comment between two items ends the list.
- In data syntax, a call with a short name after `pw=` reads as a value, such as `pw=G(...)` in a minified script. In code syntax it stays.
