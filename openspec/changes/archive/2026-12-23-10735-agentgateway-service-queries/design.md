# Design

## Decisions
- **SLO 5 selects the route.** The route counts each request, also one that the Gateway refuses before it selects a backend. The Gateway writes `backend="unknown"` for such a request.
- **The default of `ServiceSpec` selects the backend.** The backend holds the name and the namespace of the Kubernetes Service, and the template already needs a Service with the name of the workload.
- **SLO 6 counts by `reason`.** `reason!="Upstream", status=~"5.."` selects the failures that the Gateway answers. An answer of `brain-mcp` has the reason `Upstream`, and `devops_cli_brain_mcp_requests_total` counts its outcome, so no failure counts two times.
- **The two `traefik_entrypoint_*` facts stay.** Traefik still gets about 2,900 requests a day for the hosts with an Ingress object.

## Rejected alternatives
- The label `route` as the default: 22 of the 25 routes of the cluster do not have the name of their workload, such as `monitoring/grafana-ingress`.
- The status codes `502|503|504` for SLO 6: a 503 of `brain-mcp` itself has the reason `Upstream`, and the outcome already counts it.
- One query over Traefik and agentgateway: Prometheus holds no live Traefik series for the two services, so the second part finds nothing.
- Removal of the Traefik chart and of the `IngressRoute` reader: `kubectl get ingress,ingressroute -A` shows 8 Ingress objects and 1 IngressRoute.
