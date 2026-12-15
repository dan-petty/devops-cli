# Design: Refuse a ConfigMap over the Kubernetes annotation limit

## Context

`AGENTS.md` rule 11 requires a check when an external constraint prevents fixing the root cause. The 262,144-byte annotation limit is enforced by the Kubernetes API server, and #7932 rejected switching the entire stack apply path to `--server-side`.

## Decisions

- **Tool**: Use `trivy config` with a custom Rego policy in `.trivy/checks/configmap-size.rego`. Trivy is already installed in the devtools image and copied into the `Static Analysis` CI job (`in-use` verdict in the #8336 alternatives check).
- **Threshold**: Fail when `count(json.marshal(input)) > 245760` (262,144 bytes minus 16 KiB). The margin covers Trivy's `__defsec_metadata` fields and leaves headroom before the API limit.
- **Offline determinism**: Pass `--skip-check-update`, `--disable-telemetry`, and `--ignore-policy .trivy/ignore-builtin.rego` in the hook so the hook checks only custom `USER-*` rules both on fresh CI runners (no cached Trivy check bundle) and in local devcontainers, without touching `Security Scan`.
- **Stage and trigger**: Match `^k8s/` in stage `manual` with `pass_filenames: false`, matching `kube-linter` and `kubeconform` so `make lint` and `Static Analysis` run it.
