# Proposal: #10854

## Why

A failed read of `kube_namespace_labels` gave an empty list. The review then skipped each `{namespaces}` fact with the text "no namespace carries the labels". A Prometheus outage thus looked like a missing label.

## What Changes

- A failed read of the labels gives each fact that holds `{namespaces}` the status `error`, with the error of the read.
- No address of Prometheus gives the reason of the unset setting `prometheus.url`, not the text of a missing label.
- The SRE section gives the error of the read as the reason of its empty error timeline.

## Capabilities

- `roadmap-project-review-namespaces`

## Impact

A short Prometheus failure now marks about 10 facts `error`, not `skipped`. The other facts of the review are read as before.

## Feasibility

`dispatch.py` caught the read errors with `except _READ_ERRORS: return []`.

## Existing Tool Considered

No tool is needed: the fix keeps the error that the reader already raises.
