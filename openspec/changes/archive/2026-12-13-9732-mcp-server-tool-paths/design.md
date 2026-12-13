# Design

## Decisions

- **Pod ports in egress rules.** kube-router matches a NetworkPolicy port against the destination port after kube-proxy translates the Service address, so each egress rule names the container port: 8080 for `argocd-server`, 3000 for Grafana, 9090 for `prometheus-server`.
- **Prometheus URL in the Deployment.** The URL goes into the environment of the Deployment, as CronJob `openrouter-reconcile` sets it, and not into the shared ConfigMap. Thus no other pod of the stack starts to call Prometheus.
- **The probe of `k8s_logs` is a SubjectAccessReview.** The check already reviews `delete` on `pods`. A review of `get` on `pods/log` proves the one missing permission, and needs no pod name and no log text.

## Rejected alternatives

- **Keep TCP 80 and 443 next to 8080.** No pod of `argocd` or `monitoring` that this client calls listens on 80 or 443, so the ports open nothing and only mislead the reader.
- **`prometheus.url` in `k8s/devops/configmap.yaml`.** Each pod that loads the ConfigMap would get a Prometheus URL, and the jobs that do not need one would call it.
- **Call `k8s_logs` in the check.** The tool row fails on any `error:` in the output, and a log line is free text. The check would fail with no fault of the server.
- **A Role per namespace for `pods/log`.** The tool takes any namespace, and `k8s_pods` already lists the pods of each namespace with the ClusterRole.
