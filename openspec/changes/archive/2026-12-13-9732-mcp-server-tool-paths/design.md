# Design

## Decisions

- **Pod ports in egress rules.** kube-router matches a NetworkPolicy port against the destination port after kube-proxy translates the Service address, so each egress rule names the container port: 8080 for `argocd-server`, 3000 for Grafana, 9090 for `prometheus-server`. Proof: `kubectl explain networkpolicy.spec.egress.ports.port` (v1.37.3+k3s1) says "a numerical or named port on a pod". A throwaway pod with a copy of the new policy got HTTP 200 from `http://argocd-server.argocd.svc/healthz` (Service port 80), and the policy names 8080 alone.
- **Prometheus URL in the Deployment.** The URL goes into the environment of the Deployment, as CronJob `openrouter-reconcile` sets it, and not into the shared ConfigMap. Thus no other pod of the stack starts to call Prometheus.
- **Pod logs of namespace `devops` only.** ClusterRole `mcp-server-pod-logs` grants `get` on `pods/log`, and RoleBinding `mcp-server-pod-logs` applies it in namespace `devops` only. Each client of `/planning/mcp` reads what the tools read, and dan-petty/homelab admits Open WebUI in namespace `llm` (policy `mcp-server-open-webui`). A log line goes into the context of the model, and `mask_secrets` (`src/devops_cli/ai/mcp/server.py:80`) masks only known patterns. The Kubernetes [RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/) ask for a namespace grant where possible. An environment that needs more adds a RoleBinding of the same ClusterRole in each namespace. Role `roadmap-service-jobs` also grants `pods/log` in `devops` only (docs/CLUSTER.md).
- **The probe of `k8s_logs` is a SubjectAccessReview.** The check already reviews `delete` on `pods`. A review of `get` on `pods/log` proves the one missing permission, and needs no pod name and no log text.

## Rejected alternatives

- **Keep TCP 80 and 443 next to 8080.** No pod of `argocd` or `monitoring` that this client calls listens on 80 or 443, so the ports open nothing and only mislead the reader.
- **`prometheus.url` in `k8s/devops/configmap.yaml`.** Each pod that loads the ConfigMap would get a Prometheus URL, and the jobs that do not need one would call it.
- **Call `k8s_logs` in the check.** The tool row fails on any `error:` in the output, and a log line is free text. The check would fail with no fault of the server.
- **`pods/log` in the ClusterRole `mcp-server`.** Each client of the tool could then read the logs of 230 pods in 32 namespaces (count of 2026-12-13), `kube-system`, `external-secrets` and `cert-manager` among them. A pod spec, which `k8s_pods` reads, holds no output of a program, but a log can hold a value that a program printed.
