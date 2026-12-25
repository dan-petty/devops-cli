# Proposal: #11465

## Why

The rules for a value after a credential name in `src/devops_cli/security/sanitizer.py` each hold their own set of characters for the value, and `_NAMED_VALUE_RE` holds one more definition. The spec does not state one end of a value for all these rules (#11465).

## What Changes

- `_quoted` reads a value in quote marks to its closing mark, for each rule that uses it.
- The rules for a value with a format (`client_secret`, `aws_secret_access_key`, `api_key`) read the value to its end.
- The rule for a bearer token reads the characters of RFC 6750.
- The spec `secret-masking` states the end of a value.

## Capabilities

- Modified: `secret-masking` (four new requirements and one changed requirement).

## Impact

- Code: `src/devops_cli/security/sanitizer.py`
- Tests: `tests/security/test_secret_redaction.py`
- No option, setting, label or dependency changes. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- `_build_secret_patterns` holds a different set of characters in the rules for `password`, `client_secret`, `aws_secret_access_key` and `api_key`.
- The mask breaks none of 12,768 JSON documents with a cut value that the rules of `main` leave valid. The documents have 1 to 4 levels, each level in a string of the level above it. In random documents with more than one cut value, both sets of rules break about 3 percent.
- One line of the 2.1 million lines of the repository changes, in `docs/agent/archive/calibration-records.md`. It cites a value in quote marks.
- The time grows with the length of the text and not faster, for the slowest 8 of 836 repeated parts, from 20,000 to 80,000 characters. The mean time for each line of a sample of this repository grows by 3 to 6 percent.

## Existing Tool Considered

No new tool. The change is in the patterns that #11340 compared with detect-secrets, gitleaks and secretscreen. Cost: about 1,500 tokens of code.
