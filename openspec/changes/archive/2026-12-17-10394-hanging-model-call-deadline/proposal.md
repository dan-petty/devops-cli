# Proposal: #10394

## Why

`test_a_hanging_stage_model_call_ends_in_timeout_with_one_request` failed on a busy host (#10394). Its deadline was 150 ms of real time, and the setup of the phase used that time, so the model got no request.

## What Changes

- The test holds the wall clock still with `time-machine` while the phase runs, and gives a deadline of 2 s. The setup then takes no part of the deadline.

No product code changes.

## Capabilities

None. The change alters no behavior that a consumer observes, so it sets `skip_specs: true` and has no spec delta.

## Impact

One test file.

## Feasibility

With a delay of 0.3 s added to the workspace setup, the old test saw 0 requests in place of 1. With a delay of 2.5 s, the new test saw its 1 request.

## Existing Tool Considered

`time-machine`, which the project already uses. The change builds nothing.
