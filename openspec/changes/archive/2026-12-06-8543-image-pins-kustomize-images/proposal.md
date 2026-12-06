# Proposal: #8543

## Why
`devops k8s image-pins` renders Argo CD Application path sources via `render_path_source` without applying `spec.source.kustomize.images`. When digests move from `ImageUpdater` annotations into `kustomize.images` (ADR 0055), the path render reads unpinned placeholder tags and refuses them.

## What Changes
- Apply `spec.source.kustomize.images` overrides through a temporary kustomization overlay built with `kubectl kustomize --load-restrictor LoadRestrictionsNone` in `render_path_source`.
- Reuse `parse_kustomize_image` in `devops_cli.argo.image_pins` to map `[<name>=]<newName>[:<tag>][@<digest>]` strings to Kustomize `images:` entries.
- Update `write_application_renders` (`_write_application_sources`) to call `render_path_source` so all Application renders apply `kustomize.images`.
- Update `docs/CLUSTER.md`, command help in `src/devops_cli/commands/k8s/image_pins.py`, and regenerated `docs/commands/k8s.md`.

## Capabilities
- `k8s-image-pins`: path-source rendering applies `spec.source.kustomize.images`.

## Impact
Path-source Applications without `kustomize.images` behave unchanged; path-source Applications with `kustomize.images` resolve overridden tags and digests cleanly.

## Feasibility
Confirmed locally against `kubectl kustomize --load-restrictor LoadRestrictionsNone` on an overlay referencing a base with `configurations: [kustomizeconfig.yaml]`.

## Existing Tool Considered
Reuses Kustomize (`kubectl kustomize`) already in use in the repository (`alternatives` check verdict: `in-use`), avoiding Python YAML image-field rewriting.
