# Proposal: #11796

## Why
JSON permits the escape `\u0022` for a quote mark in a string, and `System.Text.Json` of .NET writes it by default. The rules did not find a key between two such escapes, so its value stayed readable from depth 1.

## What Changes
- `_has_deep_quote_mark` returns true for a text with `\u0022`, so the pass of #11776 decodes the string.

The spec delta is in the change of #11776, because one requirement holds the rule of the two items.

## Capabilities
None in this folder. See the change of #11776.

## Impact
`src/devops_cli/security/sanitizer.py` and `tests/security/test_secret_redaction.py`.

## Feasibility
On `main` at `894c65815`, the script of the issue prints `readable` at depths 1 through 4. With this change it prints `masked` at depths 0 through 4.

## Existing Tool Considered
`json` of the standard library decodes and encodes each string. No new tool is necessary.
