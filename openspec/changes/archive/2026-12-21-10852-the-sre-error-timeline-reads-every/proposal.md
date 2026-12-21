# Proposal: #10852

## Why

The SRE section got the raw setting `roadmap.project_review.namespaces`, which is empty by default. Its Loki read then matched `namespace=~".+"`, so each report showed the error lines of every namespace of the cluster.

## What Changes

- `run_review` gives the namespaces of the review, which the catalog resolved, to the SRE section.
- The error timeline reads only those namespaces. With no namespace it sends no Loki read, and `incident.error_log_reason` tells why.
- The dry run shows a placeholder for the namespaces and lists the read of the labels.

## Capabilities

- `roadmap-project-review`
- `roadmap-project-review-sre`

## Impact

A review with no labeled namespace shows no error line in its timeline and gives the reason. Old `data.json` files load, because the new field has a default.

## Feasibility

`review.py` gave `settings.roadmap.project_review.namespaces` to `evaluate_sre`, and `sre.py` used `.+` for an empty list.

## Existing Tool Considered

No tool is needed: the fix gives the existing resolution of #10659 to one more caller.
