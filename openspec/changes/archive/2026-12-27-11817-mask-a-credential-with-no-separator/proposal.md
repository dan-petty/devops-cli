# Proposal: #11817

## Why

In a JSON string, `redact_text` leaves a credential readable when it has no separator after its name, such as `Bearer <value>` or `--password <value>`, and starts the line after another credential (#11817). The value before the line break takes the escape of the break and the name. The value after the name then has no name, so no rule reads it. `_NEXT_LINE` ends a value only before white space, or before a name with `:` or `=`.

## What Changes

- `_NEXT_LINE` also ends a value before a name that the rules read with a space after it: `token`, `bearer`, `basic`, `secret`, `password` and `api_key`, alone or after a prefix such as `--` or `--db-`.
- The pull request also closes #11894. Without it, this change would show a value that `main` hides: in `secret DB_PASSWORD=<value>`, the rule for `secret` takes the name as the value. In JSON text after another credential, the first value took the word `secret`, so `main` masked the line by chance.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `secret-masking`: the requirement "A bare value in JSON text ends at the end of its line" names the third end of a value and gains two scenarios.

## Impact

- Code: `src/devops_cli/security/sanitizer.py` (`_NEXT_LINE`).
- Tests: `tests/security/test_secret_redaction.py`.
- No option, setting, message, manifest or dependency change. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- The script of the issue prints `False True` two times on `main` at e0f0c4a46.
- 60,000 random texts with one to four credentials each, in plain text and in one to three JSON strings: 4,503 values that `main` leaves readable are masked with both changes, no value that `main` masks is readable, and each result stays valid JSON.
- 120,000 more texts have values of 5 to 30 characters, some with a credential word at the end, and long names such as `--db2-password`: 69,206 values that `main` leaves readable are masked. 2,843 values that `main` hides are readable. All but 17 of them have fewer than 8 characters, the shortest value that the rules read, and 14 of the 17 are such a value with its `=`. `main` read each of these together with the next line, so it hid the value by chance.
- The time for a JSON log of 328,000 characters with no credential changes by less than 2 % (median of 15 runs). A text with many credentials takes about 10 % more. The slowest text of the test, a value with 2,000 escapes that each have 45 hyphens after them, takes 39 ms in the place of 34 ms.

## Existing Tool Considered

The alternatives check of 2026-12-26 in the issue body gives the verdict none. The change extends one rule of the masker of this project and builds no new component. Cost: about 10 lines of code, 60 lines of tests and 15,000 tokens.
