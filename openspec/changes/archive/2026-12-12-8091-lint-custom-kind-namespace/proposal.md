# Proposal: Set the Destination Namespace on Namespaced Custom Kinds (#8091)

## Why

`devops k8s lint` sets the destination namespace on built-in namespaced kinds of a path source with no `kustomization.yaml`, through the `set-namespace` KRM function. The function cannot read the scope of a custom kind, so a custom resource stays without a namespace and the lint shows a render that Argo CD does not make.

## What Changes

- Read `spec.group`, `spec.names.kind` and `spec.scope` of each CRD in the folder. Set `metadata.namespace` on a custom resource of a `Namespaced` kind in the lint, and send it no function call. Leave a custom resource of a `Cluster` kind, or with no CRD in the folder, without a namespace.
- Update the help of `devops k8s lint`, its generated page and the `k8s-lint` spec.

## Impact

- `src/devops_cli/k8s/image_pins.py`, `src/devops_cli/commands/k8s/security_audit.py`, `docs/commands/k8s.md`, `docs/CLI_REFERENCE.md`
- `tests/k8s/test_image_pins.py`, `openspec/specs/k8s-lint/spec.md`
