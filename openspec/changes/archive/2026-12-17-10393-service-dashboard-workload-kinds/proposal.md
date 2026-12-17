# Proposal: #10393

## Why

The SRE template of the service dashboards finds the pods of each workload with `$workload-[a-z0-9]+-[a-z0-9]+`, the names of the pods of a Deployment. The Saturation, Capacity and Logs panels of a StatefulSet, a DaemonSet, a Job and a CloudNativePG cluster get no series. The pattern of the Deployment `llm-gateway` also matches the database pods `llm-gateway-db-1` and `llm-gateway-db-2`.

## What Changes

- `ServiceSpec` takes the field `kind`: `Deployment` (default), `StatefulSet`, `DaemonSet`, `Job`, `CronJob` or `Cluster` (CloudNativePG).
- The kind gives the pod matcher of the Saturation, Capacity and Logs queries. A generated suffix takes only the characters that Kubernetes writes in it, and it has 5 of them.
- A spec with `variables` takes no other kind than `Deployment`: its variables list Deployments.

## Capabilities

### Modified Capabilities

- `service-dashboard-template`: the pod matcher of each kind of workload.

## Impact

- The queries of each dashboard of a Deployment change: dan-petty/homelab regenerates its dashboards with the release.
- A table of a workload of another kind must set `kind`. dan-petty/homelab sets it and turns the logs on again (homelab#301).
- The pods of a Job with `completionMode: Indexed` carry an index, and the matcher of `Job` does not take it.

## Feasibility

- The premise is confirmed: `src/devops_cli/grafana/service_dashboard.py` of `origin/main` held one pattern, and `re.fullmatch` of `llm-gateway-[a-z0-9]+-[a-z0-9]+` matches `llm-gateway-db-1`.
- The suffix characters are the constant `alphanums` of `k8s.io/apimachinery/pkg/util/rand`: `bcdfghjklmnpqrstvwxz2456789`.

## Existing Tool Considered

The kubernetes-mixin recording rule `namespace_workload_pod:kube_pod_owner:relabel` gives the workload of a pod from kube-state-metrics. A PromQL query can join it, but the Loki queries of the Logs row cannot, so the template still needs a pod matcher. The build is one mapping of 6 kinds: about 30 lines, 10,000 tokens and 15 minutes.
