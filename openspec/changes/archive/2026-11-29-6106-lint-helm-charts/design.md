# Design: Render Helm chart sources in devops k8s lint

## Context

`devops k8s lint` (no target) calls `write_path_renders` (`src/devops_cli/k8s/app_render.py`) to build path sources into `workdir/renders/<app>-<index>.yaml` and runs `run_kubelinter_scan` with `require_objects=True`. Meanwhile, `src/devops_cli/k8s/image_pins.py` already renders both path and chart sources via `application_renders` using `helm template ... --skip-tests --values ...` and `kubectl kustomize`.

## Goals / Non-Goals

- Goals:
  - Reuse `application_renders` so `devops k8s lint` (no target) renders both chart sources and path sources into `<workdir>/renders/<app>-<index>.yaml`.
  - Keep fetched git checkouts and temporary chart kustomization folders outside `<workdir>/renders` so `kube-linter` inspects only final rendered manifests.
  - Fail with exit 1 and an explicit message when a Helm chart source renders no Kubernetes object.
  - Keep `devops k8s lint <target>` (such as `k8s/devops`) Kustomize-only with zero `helm template` calls.
- Non-Goals:
  - Changing `write_path_renders` (tested independently in `tests/k8s/test_app_render.py`).
  - Adding chart lint exception mechanisms or CI jobs (owned by `dan-petty/homelab#309`).

## Decisions

- **Add `write_application_renders` in `src/devops_cli/k8s/image_pins.py`**: Avoid circular imports (`image_pins` already imports `app_render.render_path_source`) and reuse `_chart_command`, `_render_chart`, `SourceTrees`, and `application_renders` directly.
- **Empty chart check per chart source**: Inspect rendered YAML documents with `yaml.compose_all` (`YAML_SAFE_LOADER`); if a chart source yields no `MappingNode`, raise `ImagePinError` (caught as `KubernetesError` in `k8s_lint`, printed cleanly with `print_error(..., safe=True)` + `typer.Exit(1)`) naming the Application, chart, and that the chart render has no object.

## Risks / Trade-offs

- If `helm template` returns malformed non-empty YAML, `build_manifest_path` inside `_render_chart` already normalizes it via `kubectl kustomize`. If `helm template` exits non-zero, `ImagePinError` surfaces Helm's stderr via the same error handler.
