# Proposal: #7889

## Why
With no TARGET, `devops k8s lint` fails on an environment tree whose charts another check lints (#7889). Since #6106 it renders each chart source, with two defects:

- A chart object that names no namespace gets none, so kube-linter cannot match a chart pod to a NetworkPolicy or a ServiceAccount. It reports objects that exist as missing.
- kube-linter takes an exception for one object only from an annotation of that object. A tree that keeps its chart exceptions in its own check cannot give them to this lint, and the lint has no way to leave the charts to that check.

## What Changes
- With no TARGET, each namespaced object of a chart render that names no namespace takes the destination namespace of its Application, as Argo CD applies it.
- `devops k8s lint` gets `--charts/--no-charts`, with `--charts` as the default. With `--no-charts`, it renders no chart source, lints the path builds, and names as `<application>/<chart>` each chart source that it did not lint.
- Path builds and `devops k8s image-pins` do not change.

## Capabilities
- Modified: `k8s-lint`.

## Impact
A tree whose charts another check lints calls `devops k8s lint --no-charts`. The default run still fails on each chart finding, also on one for which the tree records an exception of its own. A path folder with no kustomization, whose object names no namespace, still reaches kube-linter with none (#7899).

## Feasibility
Measured on 2026-11-30 on `main` of dan-petty/homelab at `795c247`, with the tools of its `mise.lock` (helm 4.3.2, kubectl 1.37.3 with Kustomize 5.8.1, kube-linter 0.8.3) and its `.kube-linter.yaml`, on the renders of `write_application_renders`:

- With no destination namespace, kube-linter gave 172 findings. Three had no exception in `.kube-linter-charts.yaml`: `non-existent-service-account` on `mattermost-operator` and on `qdrant`, and `non-isolated-pod` on `qdrant`.
- With the destination namespace on the chart renders, it gave 169 findings, and each of the 169 had an exception in that file. The CPU time of the kube-linter run was 342 s, against 328 s with none.
- Each object of a path build that named no namespace was of a cluster-scoped kind.
- `kubectl kustomize` with the builtin `NamespaceTransformer` and `unsetOnly: true` gave the namespace to a ServiceAccount, a custom object and an item of a `List` that named none. It kept the namespace of a Deployment and of a RoleBinding, and gave none to a ClusterRole, a ClusterRoleBinding or a CustomResourceDefinition.

The change fits one pull request.

## Existing Tool Considered
Kustomize (Apache-2.0), which `kubectl kustomize` holds and each chart render already passes through. Its builtin `NamespaceTransformer` with `unsetOnly: true` sets the namespace, so devops-cli parses and writes no YAML object for it. kube-linter 0.8.3 sets no namespace, and `helm template --namespace` writes none into an object whose template omits it. The change deletes no code.
