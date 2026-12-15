# Design: Give infra-apply agent cluster access

## Context

The phased `infra-apply` runner Job runs `prepare` and `publish` with the GitHub App private key and `agent` with the model/SSH credentials (`ADR 0061`). The apply health gate and node operations (`src/devops_cli/infra/nodes.py`) run `kubectl` inside `agent`.

## Decisions

- **Rotating projected token on `agent` only**: Keep `automountServiceAccountToken: false` on both ServiceAccount `devops-cli-infra-apply` and the pod spec. Project a 3600-second `serviceAccountToken` and `kube-root-ca.crt` into volume `infra-token` alongside ConfigMap `devops-cli-infra-kubeconfig`, and mount both read-only with `KUBECONFIG=/etc/devops-cli/kubeconfig/config` on `agent` only. `prepare` and `publish` never receive Kubernetes credentials.
- **Least-privilege RBAC**: Grant `nodes` (`get`, `list`, `patch`), `pods`/`persistentvolumeclaims`/`persistentvolumes` (`get`, `list`), `pods/eviction` (`create`), `apps/daemonsets` (`get` for `kubectl drain --ignore-daemonsets`), `postgresql.cnpg.io/clusters` (`get`, `list`, `patch`), and `argoproj.io/applications` (`get`). Grant no `delete` on `pods` and no access to `secrets`.
- **Single admission policy enforcement**: Extend `roadmap-service-jobs` with `variables.infraApply` (`app.kubernetes.io/component == "roadmap-infra-apply"`) to require `devops-cli-infra-apply` on `infra-apply` and `devops-cli` on all other rows, and to admit `infra-token`, `kubeconfig`, their read-only mounts, and `KUBECONFIG` solely on `agent` of `infra-apply`.
- **Fixed in-cluster context**: Write `kube_context: in-cluster` for each `infra.repos` entry in `render_devops_configmap_content` so `devops infra apply` resolves the in-cluster kubeconfig without leaking workstation context names.
- **Scoped API server egress**: Add NetworkPolicy `runner-infra-apply-apiserver-egress` matching `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: roadmap-infra-apply` for TCP 6443.
