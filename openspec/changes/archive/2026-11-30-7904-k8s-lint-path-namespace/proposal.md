# Proposal: #7904

## Why
With no TARGET, `devops k8s lint` fails on an environment tree that it passed before #7889 (#7904). Only the chart renders take the destination namespace of their Application. A Kustomize build of a path source, whose object names no namespace, keeps none. kube-linter then does not match a chart pod with the ServiceAccount or the NetworkPolicy of that build, and reports both as missing. A destination that names no namespace fails in the same way, because the chart renders take `default`.

## What Changes
- With no TARGET, each namespaced object of a Kustomize build of a path source that names no namespace takes the namespace that the destination of its Application names, as an object of a chart render does.
- With a destination that names no namespace, no render gets one. `helm template` still gets `--namespace default`.
- The help of `devops k8s lint` states it, so the command documents and the MCP tool description change.
- The `k8s` row of `devops ci` checks the build of a path source with the real `kubectl`.
- The comment of the transformer and the design of this change correct a statement of #7889: `setRoleBindingSubjects: none` does not keep each reference. Kustomize gives a reference to an object that it moved the namespace of that object.
- A path folder with no kustomization and `devops k8s image-pins` do not change.

## Capabilities
- Modified: `k8s-lint`.

## Impact
A tree whose chart pods need objects of a Kustomize path source passes again. A tree whose chart pods need objects of a path folder with no kustomization still fails (#7899). A path source that holds an object with no namespace, and a second object of the same kind and name in the destination namespace, now fails the build: Argo CD applies both to one object.

## Feasibility
Measured on 2026-11-30 with helm 4.3.2, kubectl 1.37.3 (Kustomize 5.8.1) and kube-linter 0.8.3.

- One Application held a chart with a Deployment of `serviceAccountName: web` and a Kustomize path source with that ServiceAccount and a NetworkPolicy, none with a namespace. The chart repository ran on the loopback interface. Commit 1966142ab passed it with the destination namespace `web` and with none. Commit 8f7654ab6 reported `non-existent-service-account` and `non-isolated-pod` in both runs. This change passes both.
- On `main` of dan-petty/homelab at `5ccbd2e`, the path sources build 464 objects before and after the change. Five objects get a namespace: two ValidatingAdmissionPolicy, two ValidatingAdmissionPolicyBinding and one NodeFeatureRule, each cluster-scoped. kube-linter, with `.kube-linter.yaml` of dan-petty/github-workflows v0.2.0, gave no finding before and after.
- kube-linter reads no namespace and `default` as two namespaces: a Deployment of one with the ServiceAccount of the other gives `non-existent-service-account`.

The change fits one pull request.

## Existing Tool Considered
Kustomize (Apache-2.0), which `kubectl kustomize` holds. Its builtin `NamespaceTransformer` already sets the namespace of the chart renders, and now also that of the path builds. No tool is built here. The change deletes no code.
