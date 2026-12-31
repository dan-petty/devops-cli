# Proposal: #12244

## Why

The agent pods of `roadmap-implement` and `roadmap-stage` reach public hosts only through the proxy `agent-egress`, which looks up the hosts itself (#11328). So the pods need the names of cluster services only (#12244). Their policy still admits the name server of the cluster, which answers public names too.

## What Changes

- Deployment `agent-dns` (`k8s/devops/agent-dns/`) runs CoreDNS as the name server of these pods. It forwards the names of `cluster.local` and answers each other name with NXDOMAIN.
- The two templates set `dnsPolicy: None` and the address of the server through their parameter `agent-dns`.
- The policy `agent-egress-client` admits the pods to this server and to no port 53.
- The check `agent-pod-public-egress` also flags port 53. The checks `agent-pod-dns` and `agent-dns-cluster-names` are new, and `gvisor-pod-limits` admits the new lines of the `podSpecPatch`.
- The base holds a documentation address. The environment repository patches the real one.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `agent-egress-proxy`: the lookups of the agent pods.
- `argo-workflow-templates`: the fixed form of the `podSpecPatch`.

## Impact

- `k8s/devops`, `.kube-linter.yaml`, `docs/CLUSTER.md`, `k8s/README.md`, `SECURITY.md` and ADR 0084. No source code changes.
- `dan-petty/homelab`: two patches of Application `devops`, before the release that holds this change.
- A tool in these pods that ignores `HTTPS_PROXY` fails at the lookup. Before, it failed at the connection.

## Feasibility

- A k3s v1.37.4 node with gVisor ran the rendered policies, `agent-dns`, `agent-egress` and pods with the labels and the `podSpecPatch` of the two templates. Stand-ins took the place of the services. Each pod reached each service that it reached before. A name outside the cluster got NXDOMAIN and came to no other name server. The proxy still looked up `pypi.org`.
- CoreDNS v1.15.0 started as uid 10001 with a read-only root and used about 11 MB of memory.
- Argo Workflows v4.1.8 reads a parameter from a ConfigMap with the label `workflows.argoproj.io/configmap-type: Parameter` (`setGlobalParameters` in `workflow/controller/operator.go`) and fills the `podSpecPatch` of a template with it (`processPodSpecPatch` in `workflow/controller/workflowpod.go`). This comes from its source. No Argo controller ran in the test.
- Kustomize skips a patch whose object is not in the build: the two patches changed nothing in a build of the base before this change.

## Existing Tool Considered

CoreDNS is the name server that the cluster runs already, and the change writes no code. ADR 0084 holds the other options.
