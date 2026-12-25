# Proposal: #11397

## Why

The rule for `api_key` in `src/devops_cli/security/sanitizer.py` takes any quote mark after the value. For a value in `'` that a log cut, it takes the `"` that ends the JSON string, and the JSON breaks (#11397).

## What Changes

- The rule for `api_key`, `access_token`, `bearer_token` and `auth_token` removes a quote mark after the value only when a mark of the same kind opened it.
- The spec `secret-masking` states this rule.

## Capabilities

- Modified: `secret-masking` (one new requirement).

## Impact

- Code: `src/devops_cli/security/sanitizer.py`
- Tests: `tests/security/test_secret_redaction.py`
- No option, setting, output format or dependency changes. The change fits one pull request with #11350, which edits the same files.

## Feasibility

**Premise verdict:** holds

- `redact_text` gives `{"x": "api_key=<masked-api-key>, "n": 1}` for the text of #11397 with the rules of `main`.
- The 1,200,000 generated texts of #11350 hold values of `api_key` with each pair of marks. The new rule shows no value that the rule of `main` masks.

## Existing Tool Considered

No new tool. The change is in one pattern. Cost: about 100 tokens of code.
