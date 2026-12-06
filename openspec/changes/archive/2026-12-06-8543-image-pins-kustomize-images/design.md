# Design

## Decisions
- Generate a temporary overlay directory holding `kustomization.yaml` with `resources:` pointing to the path source folder (or its YAML manifests when not a kustomization) and `images:` entries parsed via `parse_kustomize_image`, then invoke `build_manifest_path(overlay, load_restrictor="LoadRestrictionsNone")`.
- Delegate `_write_application_sources` path-source builds in `devops_cli.k8s.image_pins` to `render_path_source` so catalog, security-audit, and image-pins renders share one code path.

## Rejected alternatives
- Rewrite `image` fields in Python: rejected because it duplicates Kustomize's `images` transformer and `kustomizeconfig.yaml` field-spec rules and can diverge from Argo CD.
- Two-pass build (flatten resources, then build `images:` overlay): rejected because flattening drops `configurations:` (`kustomizeconfig.yaml`) custom image paths such as `WorkflowTemplate` templates.
