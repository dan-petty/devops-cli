# Change: Render Helm chart sources in devops k8s lint

## Why

With no target, `devops k8s lint` currently renders only the path sources of Argo CD Applications (`write_path_renders`), skipping all Helm chart sources. Chart misconfigurations in environment repositories therefore go unchecked by kube-linter.

## What Changes

- **Render chart sources alongside path sources**: Add `write_application_renders` in `devops_cli.k8s.image_pins` (reusing `application_renders` / `helm template --skip-tests` with repository value files) so `devops k8s lint` without a target renders both path and chart sources and passes the combined build directory to `kube-linter` with `--config <repo>/.kube-linter.yaml`.
- **Fail empty chart renders**: Raise a Kubernetes error with a message stating that the chart render has no object when any Helm chart source produces no Kubernetes object.
- **Preserve product base scope**: Keep `devops k8s lint <target>` (including `k8s/devops`) limited to Kustomize / manifest linting with no `helm template` call.
- **Update documentation and spec**: Update `k8s_lint` help/docstring, `MESSAGES.k8s.kube_linter_tree`, and `openspec/specs/k8s-lint/spec.md`.

## Impact

- Affected specs: `k8s-lint`
- Affected code: `src/devops_cli/k8s/image_pins.py`, `src/devops_cli/commands/k8s/security_audit.py`, `src/devops_cli/lang/en/messages.py`
- Affected tests: `tests/commands/k8s/test_k8s.py`
- Affected docs: `docs/commands/k8s.md`, `docs/CLI_REFERENCE.md` (via `k8s_lint` docstring)
