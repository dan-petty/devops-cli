# Change: Refuse a ConfigMap over the Kubernetes annotation limit

Issue: #8336

## Why

A client-side apply (`kubectl apply` and the default sync of Argo CD) stores the JSON of a Kubernetes object in `kubectl.kubernetes.io/last-applied-configuration`, and the API server refuses an object whose annotations pass 262,144 bytes. Splitting `k8s/devops/dashboards` in #7932 brought the dashboard ConfigMaps under the limit, and no check prevents them from growing past it again.

## What Changes

- Add `.trivy/checks/configmap-size.rego` in namespace `user` to deny any `ConfigMap` whose `count(json.marshal(input))` passes 245,760 bytes (262,144 minus a 16 KiB margin covering Trivy's `__defsec_metadata` fields and headroom), naming the ConfigMap and its byte count.
- Add `.trivy/ignore-builtin.rego` so the size hook evaluates only custom `USER-*` Rego checks regardless of whether a local Trivy check bundle cache is populated, while `Security Scan` (`devops scan report`) continues to run all built-in checks.
- Add the `trivy-configmap-size` pre-commit hook in `.pre-commit-config.yaml` (stage `manual`, `files: ^k8s/`, `pass_filenames: false`) that renders `k8s/devops/dashboards` with `kubectl kustomize`, fails closed on an empty render, and runs `trivy config` with `--skip-check-update`, `--disable-telemetry`, and `--exit-code 1`.
- Name `trivy` in the list of open hook tools in `docs/TESTING.md`.

## Impact

- Affected specs: `trivy-configmap-size-hook` (added)
- Affected files: `.trivy/checks/configmap-size.rego`, `.trivy/ignore-builtin.rego`, `.pre-commit-config.yaml`, `docs/TESTING.md`
