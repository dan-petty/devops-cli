# Design

## Decisions
- `Ingress` hosts come first, so a cluster with both kinds keeps its addresses.
- A wildcard hostname is not an address. Discovery skips it.
- Remove the Ingress file from the `infra` stack table. The Application `ingress` owns the routes.

## Rejected alternatives
- Skip a listed manifest that is not in the tree: it hides a missing file (#7290).
- Apply `ingress/http-routes.yaml` in place of the file: `deploy-stack` does not install the Gateway API or agentgateway yet (#10735).
