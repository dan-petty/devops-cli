# Proposal: #10402

## Why

`devops k8s catalog` refuses a service table whose `namespace` and `workload` name no rendered workload. The SeaweedFS operator makes the Deployment `seaweedfs-s3` from a `Seaweed` object, so no render holds it, and dan-petty/homelab cannot add the dashboard of the service `object-store`.

## What Changes

- A service table takes the field `catalog_service`, the service of `catalog.toml` that owns a workload that an operator makes.
- The catalog joins such a table to that service. It refuses an unknown service, a service with no workload in the namespace of the table, and the field on a rendered workload.
- The refusal of an unknown workload names the field.

## Capabilities

### Modified Capabilities

- `k8s-service-catalog`: the join of a dashboard of an operator workload.

## Impact

- dan-petty/homelab sets `catalog_service = "object-store"` in the table of `seaweedfs-s3` (homelab#301).
- No render holds the workload, so the catalog cannot check its name.

## Feasibility

The premise is confirmed: `_load_and_join_dashboards` of `origin/main` joined only the workloads of the render, and `k8s/CATALOG.md` of dan-petty/homelab lists no `seaweedfs-s3` in the namespace `object-store`.

## Existing Tool Considered

No open tool joins the tables of this catalog. The build is one field and one function: about 40 lines and 10,000 tokens.
