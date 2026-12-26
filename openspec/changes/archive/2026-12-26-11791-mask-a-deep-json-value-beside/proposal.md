# Proposal: #11791

## Why
A JSON document inside four or more strings can hold a credential and an `export` line with a second one. The rules for one string ran first and changed the backslashes of the outer strings. The decode then failed, and the credential stayed readable.

## What Changes
- `_mask_nested_json_strings` masks the deepest document first, and the rules for one string run last.
- `_VALUE_CHAR` reads a run of backslashes before a quote mark as a whole. It read at most 15 of them.

The spec delta is in the change of #11776, because one requirement holds the rule of the two items.

## Capabilities
None in this folder. See the change of #11776.

## Impact
`src/devops_cli/security/sanitizer.py` and `tests/security/test_secret_redaction.py`.

## Feasibility
On `main` at `894c65815`, the script of the issue prints `readable` from depth 2. With this change it prints `masked valid` for depths 0 through 7 in the two orders.

## Existing Tool Considered
`json` of the standard library decodes and encodes each string. No new tool is necessary.
