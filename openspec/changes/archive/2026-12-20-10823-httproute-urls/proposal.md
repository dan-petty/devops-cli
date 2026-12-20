# Proposal: #10823

## Why
`devops` finds service addresses only from `Ingress` objects. A cluster that serves its private hosts with `HTTPRoute` alone gets no address from `repos gitea connect` or the URL setup of `deploy-stack`, and `cluster check --stack gitea` fails.

## What Changes
- URL discovery reads `HTTPRoute` hostnames and `backendRefs` after `Ingress` rules.
- The Gitea check reads `HTTPRoute gitea-ingress` when the `Ingress` is not there.
- The Argo CD gate treats `HTTPRoute` hostnames as host fields that a patch sets.
- Stack `infra` no longer requires `ingress/ingress-routes.yaml`.

## Capabilities
### New Capabilities
- `httproute-service-discovery`: service addresses and host checks from `HTTPRoute` objects.

## Impact
`deploy-stack --stack infra` no longer applies the Ingress routes. The Argo CD Application `ingress` owns them.

## Feasibility
Confirmed in source: `_discover_ingress_hosts` ran only `kubectl get ingress`. `_tree_paths` raises a configuration error for a listed path that the tree does not hold. The homelab cluster serves 22 `HTTPRoute` objects.

## Existing Tool Considered
`kubectl get httproute` gives the objects. No new tool or library is needed: about 40 lines in existing functions.
