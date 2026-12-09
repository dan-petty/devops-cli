# Proposal: #9234

## Why
The host-path guard of the tests refuses to open `/etc/mime.types`. `mimetypes.guess_type` reads that file at its first use in a process. Before pydantic-ai 2.80.0, a library that tests import made that first call before the guard was installed. Pydantic-ai 2.80.0 (#9183) does not. The first call then happens inside a test, for example in `detect_language`, and 61 tests fail with "host path reached without a fake: /etc/mime.types".

## What Changes
`_ALLOWED_FILES` in `tests/support/host_paths.py` holds `/etc/mime.types`, next to `/etc/os-release`. A new test makes a first `mimetypes` lookup under the guard. No product code changes.

## Capabilities
Modifies `test-host-path-guard`: adds the requirement "The guard allows the system mime table".

## Impact
A test that makes the first `mimetypes` lookup of a process no longer fails the guard. Renovate #9183 can go green. The guard still refuses every other file outside the checkout, the temporary directory and the interpreter.

## Feasibility
On the head of #9183, `tests/ai/analyze/test_ai_analyze_outlines.py` fails with the message above. On main, the new test fails the same way. With the fix, the new test and `tests/ai/analyze` pass.

## Existing Tool Considered
None. `_ALLOWED_FILES` is the documented place for system files that tests may read, and the change is one entry in it.
