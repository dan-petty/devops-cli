# Proposal: #11894

## Why

`redact_text` leaves a credential readable when a credential word and a space come before a name with a value (#11894). The rule for a word with a space takes the name as the value and masks it. The rule for names runs last, finds no name, and the real value stays readable. An option such as `--password` after the word has the same result.

## What Changes

- When the text after the space is the name of a value, the rule keeps the credential word of that name. The rule for names then masks the value.
- The text before that word is masked when it has 10 characters or more, the shortest text that the rule reads as a token. So a token that ends in such a word does not become readable.
- An option such as `--password` or `db-password` after the space is no value.
- The rule for a `Bearer` token does the same.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `secret-masking`: gains the requirement "The value after two credential names is masked".

## Impact

- Code: `src/devops_cli/security/sanitizer.py`.
- Tests: `tests/security/test_secret_redaction.py`.
- No option, setting, message, manifest or dependency change. One pull request holds this change and #11817, because each one alone leaves or shows a value.

## Feasibility

**Premise verdict:** holds

- The script of the issue prints `True` three times on `main` at e0f0c4a46.
- The comparison with `main` is in the change of #11817.

## Existing Tool Considered

The change corrects one rule of the masker of this project and builds no new component. Cost: about 35 lines of code, 60 lines of tests and 40,000 tokens.
