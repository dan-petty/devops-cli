# Proposal: #10834

## Why
The catalog refuses a dashboard of a Deployment that a Gateway API controller makes, when its service renders no other workload in that namespace.

## What Changes
- `catalog_service` is accepted when an Application of the service renders a `Gateway` with the namespace and name of the dashboard workload.

## Capabilities
### New Capabilities
- `gateway-dashboard-owner`: the owner of a dashboard of a Gateway-made workload.

## Impact
No other dashboard changes. A `Gateway` of another name does not count.

## Feasibility
`make k8s-catalog` failed on the homelab `main` for dashboard `devops-ingress`. With the change, that error is gone on the same files.

## Existing Tool Considered
The rule is in this project's catalog code. No tool replaces it.
