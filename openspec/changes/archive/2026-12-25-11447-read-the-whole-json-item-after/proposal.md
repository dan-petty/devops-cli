# Proposal: #11447

## Why

The rule for credential names in `src/devops_cli/security/sanitizer.py` decides whether a quote mark ends a JSON key, as in `{"token=": [5]}`. The check reads only the character after the mark, and the spec does not state when a mark ends a key (#11447).

## What Changes

- The rule reads the text after the mark. The mark ends a key when a colon and a whole JSON item follow it. With other text directly after the colon, the mark opens a value.
- The spec `secret-masking` states the rule.

## Capabilities

- Modified: `secret-masking` (one new requirement).

## Impact

- Code: `src/devops_cli/security/sanitizer.py`
- Tests: `tests/security/test_secret_redaction.py`
- No option, setting, output format or dependency changes. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- `_NAMED_VALUE_RE` holds the check `(?!:)` after the opening mark, which reads one character.
- 738,972 random lines and documents with one credential name, with the rules of `main` and with the new ones: the new rules show no credential that `main` masks.
- 199,756 documents of 1 to 4 levels, each level in a string of the level above it, are valid JSON at each level after the mask.
- The results for each line of the repository (2,092,736 lines) do not change.
- The time grows with the length of the text and not faster, for 1,530 repeated parts of up to 80,000 characters.

## Existing Tool Considered

No new tool. The change replaces one check inside the pattern that #11340 compared with detect-secrets, gitleaks and secretscreen. Cost: about 100 tokens of code.
