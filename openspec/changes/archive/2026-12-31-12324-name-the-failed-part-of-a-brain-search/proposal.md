# Proposal: name the failed part of a brain search in the test report

## Why

On 2026-12-31 the required check `Tests & Coverage` failed on `main` at `78c76ce` (#12316). A test of `tests/commands/test_brain_endpoint_visibility.py` got an empty list, and its report named no cause. A part of a search that fails gives no record and no error: the answer names the part in `unavailable`, or has the tier `unavailable` when the brain index or the endpoint gave no answer. A debug line of `devops_cli.roadmap` names the cause, except for a part that reached the time limit. The test read the records only.

The change #12321 raised the time limit of the server in the test fixture from 8 s to 30 s. That limit was not the cause. The failed run lists its 50 slowest test phases, the last one took 1.14 s, and the failed test is not in the list. A search that reaches a limit of 8 s takes more than 8 s. The cause of the failure is not known (#12324).

## What Changes

- The search helper of the test file fails when the answer has the tier `unavailable`, or when it names a part in `unavailable`. The report shows both values, because a store that is down gives both.
- The fixture `brain_log` puts the debug lines of `devops_cli.roadmap` into the report of a test that fails.

`skip_specs: true`: only a test file changes, and no user of the program sees a difference.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

`tests/commands/test_brain_endpoint_visibility.py` only. The time limit of #12321 stays: it does no harm and agrees with the client limit of the same fixture.

## Existing Tool Considered

The fixture `caplog` of pytest keeps the log lines and prints them for a test that fails. No new tool is necessary.
