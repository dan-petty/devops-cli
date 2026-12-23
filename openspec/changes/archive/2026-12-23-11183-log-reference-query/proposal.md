# Proposal: log the search query of each reference link (#11183)

## Why

The decision point `brain.reference_relevance` is `off` in the cluster, because its step runs in a container with no model key (ADR 0061). So it has no decision record to fit. Its question can be asked again for the logged links, but the log line does not hold the search query, which is one input of the question. A sample of 5 logged links gave each other input for all 5 links, and the query for only 3.

## What Changes

- In mode `plan`, the log line of a permalink also holds the query that found it. The start of the line stays the same.
- `docs/roadmap/decision-points.md` gives the steps to fit the point from the logged links with the existing fit.

## Capabilities

### Modified Capabilities

- `log-records`: the line of a verified permalink holds its search query.

## Impact

- `src/devops_cli/roadmap/references/step.py` and the two documents. No setting, key, container, command or dependency changes.
- The point stays `off`, and its cuts file does not change.

## Feasibility

- The step holds the query of each hit already (`candidate.hit.query`), and the web search guard passed it before the search.

## Existing Tool Considered

The Python `logging` line and Loki hold the data. `join` and `fit_point_cuts` do the fit. No new tool.
