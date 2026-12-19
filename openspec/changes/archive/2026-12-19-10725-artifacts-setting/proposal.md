# Proposal: #10725

## Why
A Service job makes files that people read later. Today the job puts a result in a comment or a pod log, and it has no setting that says where an artifact goes.

## What Changes
- Add content kind `artifacts` (bucket `reports-private`, prefix `artifacts/`, private, immutable).
- Add `store/artifacts.py` with `artifact_store_prefix` and `publish_artifact`, written as `sessions.py` is.
- Add settings group `artifacts` with `enabled`, `jobs` and `max_bytes`.

## Capabilities
- content-store: a content kind for Service job artifacts, and its publish guard.

## Impact
No job publishes an artifact until `artifacts.enabled` is true and the job is in `artifacts.jobs`. The Service values and the bucket lifecycle rule are a later change in `dan-petty/homelab`.

## Feasibility
`k8s/object-store/buckets.yaml` in `dan-petty/homelab` defines bucket `reports-private`. The existing kinds `study` and `project-review-private` use it.

## Existing Tool Considered
The store client, `tenacity` retry, immutable guard and masker of the project review. No second client or retry loop is written.
