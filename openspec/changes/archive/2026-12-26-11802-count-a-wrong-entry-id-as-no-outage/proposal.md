# Proposal: #11802

## Why

SLO `brain-mcp-availability` counts the outcomes `error` and `unavailable` of the brain endpoint. One `brain_show` with a wrong id gave `error`, and with few read calls in a day it started the alert `BrainMcpAvailability` on 2026-12-26. The endpoint had given the right answer. In the other direction, an answer that is a text and no JSON counted as `ok`, and each client refuses it.

## What Changes

- `devops brain show` exits 66 (`EX_NOINPUT`) for an entry that the brain does not hold or that the caller may not read. The endpoint counts it as `missing`.
- `devops brain show` tells a store that does not answer from a missing entry. It gives the error of the store and exits 1.
- A call with a wrong argument counts as `refused`, as a call with a wrong contract does. For this, `devops brain list` with an unknown field exits 2.
- An answer of a brain tool that is no JSON object counts as `error`.
- The metric, the SLO and the runbook name each outcome. The queries of the SLO do not change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/endpoint`: the outcome of a call.
- `project-brain/service`: the exit codes of `brain show`, and its answer in an outage.
- `product-monitoring-content`: the error events of SLO 6.

## Impact

- The proposed design of the issue gives an outage of the store the outcome `missing`, see `design.md`. This change corrects that first.
- A script that reads the exit code 1 of `devops brain show` for a missing entry must read 66. The repository holds no such script. A client of an older release reads the text, which did not change.
- A job whose user of `valkey-roadmap` may not read the durable entries now gets the error of the store for `entry:<id>`, as `brain list` gives it, and not the text of a missing entry.

## Feasibility

Read on 2026-12-26 on 24b2e42a9. With the store of the test down, `devops brain show item:7` printed "The brain of acme/widgets holds no entry item:7." for an entry that the store holds. FastMCP gives an error of a tool to the middleware unchanged, so a subclass of `ToolError` can carry the exit code.

## Existing Tool Considered

None: the outcome is a label that the endpoint sets. The exit codes are the ones of `sysexits.h` and of Typer. Cost: about 60,000 tokens and 1 hour.
