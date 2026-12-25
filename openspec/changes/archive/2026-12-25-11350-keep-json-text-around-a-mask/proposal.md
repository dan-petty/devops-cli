# Proposal: #11350 and #11397

## Why

Two masking rules of `src/devops_cli/security/sanitizer.py` take text that is not part of the secret, and the JSON around it breaks.

- The rule for a URL reads up to the next white space. For the last item of a JSON list, the parser refuses the `]` after the URL. The mask `<masked-url>` then replaces the URL, the quote mark, the bracket and each field up to the next space (#11350).
- The rule for `api_key` takes any quote mark after the value. For a value in `'` that a log cut, it takes the `"` that ends the JSON string (#11397).

## What Changes

- The quote mark that ends the string with a URL ends the URL. The mark and the text after it stay.
- The rule for `api_key`, `access_token`, `bearer_token` and `auth_token` removes a quote mark after the value only when a mark of the same kind opened it.
- The spec `secret-masking` states both rules.

## Capabilities

- Modified: `secret-masking` (two new requirements).

## Impact

- Code: `src/devops_cli/security/sanitizer.py`
- Tests: `tests/security/test_secret_redaction.py`, `tests/security/test_redaction_properties.py` and `tests/ai/client/test_url_credential_masking.py`
- No option, setting, output format or dependency changes. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- `redact_text('{"urls": ["http://user:pw12345@example.com:11434"], "n": 1}')` gives `{"urls": ["<masked-url> "n": 1}` with the rules of `main`.
- `redact_text` gives `{"x": "api_key=<masked-api-key>, "n": 1}` for the text of #11397 with the rules of `main`.
- 1,200,000 generated texts, with the rules of `main` and with the new ones: JSON lists and objects up to 4 strings deep, with and without white space, Python lists, header lines and cut lines. 70,640 JSON documents that `main` breaks are valid now, and 2,336 stay broken. The new rules show 398 values that `main` replaced together with a URL before them. `main` shows each of them too when one space stands after the URL, except one value of the last limit in `design.md`.
- The time grows with the length of the text and not faster, for 1,176 repeated parts.

## Existing Tool Considered

No new tool. `urllib.parse.urlsplit` still finds the userinfo, and the change only gives it the URL without the text after its string. Cost: about 600 tokens of code.
