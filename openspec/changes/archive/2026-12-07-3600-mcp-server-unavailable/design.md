# Design

## Decisions

### The rule uses the kube-state-metrics series

The expression is the one of `BrowserUnavailable`: the available replicas of Deployment `devops/mcp-server` are below 1 and its spec replicas are above 0. A Deployment set to 0 replicas wants none, so it stays quiet.

### The alert name and the group

The alert is `McpServerUnavailable`, in the form of the other availability alerts of the file. The group is `mcp-server`, with one rule.

### The wait is 10 minutes

A roll of the Deployment that takes a new pod ends within a few minutes. A 10-minute wait keeps a roll quiet and still reports an outage within one round of an agent.

## Rejected alternatives

- `up{job="mcp-server"} == 0`. Rejected: no scrape target exists for the pod (`k8s/devops/mcp-server/` has no PodMonitor, ServiceMonitor or scrape annotation), so the series does not exist and the alert never fires.
- The kubernetes-mixin alert `KubeDeploymentReplicasMismatch` in the environment rules of dan-petty/homelab. Rejected: the live rule set does not load it, and that change lives in another repository.
- The name `McpServerDown`. Rejected: the file names its availability alerts `<Component>Unavailable`.
