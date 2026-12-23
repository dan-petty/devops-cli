# Proposal: #10735

## Why
`devops` reads Traefik series for services that a Gateway of agentgateway serves (#10735, #10866). The route of the roadmap webhooks is on the Gateway `public`, and the route of `brain-mcp` is on the Gateway `private`. Prometheus gets no Traefik series for the two services. So SLO 5 reads no new data, and SLO 6 misses each failure that the Gateway answers.

## What Changes
- SLO 5: the dashboard query cases and the review fact `prometheus.ingress_codes` read `agentgateway_requests_total` of the route `devops/roadmap-service`.
- SLO 6: the Sloth spec counts the 5xx answers that the Gateway makes for the backend `brain-mcp`.
- `ServiceSpec`: the defaults of `requests`, `errors` and `latency` select the agentgateway series of the backend that has the name of the workload.
- `k8s/devops/kustomization.yaml`: the build order loses the kind `Middleware`, because the base holds no `Middleware` and no `Ingress`.
- Documents: the texts that named Traefik for a route of agentgateway name the Gateway.

The change fits one pull request.

## References That Stay
The census is `git grep -i -n traefik -- src k8s docs`. Traefik still serves the Ingress objects of `danielpetty.com` and Pixelfed, and the IngressRoute of its own dashboard. So these references stay:

- `src/devops_cli/commands/k8s/stack_lifecycle.py`: the Traefik chart of a new cluster.
- `src/devops_cli/k8s/catalog.py`: the reader of `IngressRoute`.
- `src/devops_cli/roadmap/project_review/catalog.yaml`: the two `traefik_entrypoint_*` facts, whose definitions now name Traefik.
- `src/devops_cli/grafana/linter.py` and `docs/DESIGN.md`: the name of the product.
- `k8s/devops/roadmap-service/networkpolicy.yaml` and `route.yaml`, and the text about them in `docs/CLUSTER.md`: they say that Traefik is no source of this route.
- The benchmark texts and the review rule tests: data for other subjects.
- `docs/adr/`: the records of the decisions.

## Capabilities
- `service-dashboard-template`, `product-monitoring-content`, `roadmap-project-review-namespaces` and `k8s-environment-root`.

## Feasibility
Commands on the live cluster gave these results:

- `kubectl get httproute -A`: `devops/roadmap-service` and `devops/brain` have a parent Gateway of agentgateway. No Ingress names one of the two services.
- `count(traefik_service_requests_total{service=~"devops-roadmap-service-.*"})`: no sample. `agentgateway_requests_total{route="devops/roadmap-service"}` counts about 21,000 requests in 2 days, with the label `status`.
- `sum by (backend, reason, status) (agentgateway_requests_total)`: a failure of the Gateway has a `reason` other than `Upstream`, such as `NoHealthyBackend` and `UpstreamFailure` with 503 and `Timeout` with 504, and keeps the label `backend`. `ProxyResponseReason` in the source of agentgateway defines `Upstream` as a response from the upstream.
- `services.toml` of the environment: 2 of 16 tables use the default of `requests`. Both name the workload `roadmap-service`, so no table with the default is on Traefik.

## Existing Tool Considered
The dashboard generator, Sloth and promtool of the project cover the change. It writes no new code. It deletes the Traefik selectors and the kind `Middleware` of the build order.
