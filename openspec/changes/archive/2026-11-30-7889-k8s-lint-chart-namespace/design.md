# Design

## Decisions
- **Kustomize sets the namespace** in the build that each chart render already passes through (`_render_chart` in `src/devops_cli/k8s/image_pins.py`). The `NamespaceTransformer` has `unsetOnly: true`, so an object keeps the namespace that it names, `setRoleBindingSubjects: none`, so no RoleBinding subject changes, and the one field `metadata/namespace`.
- **The namespace is the one of `helm template --namespace`**, from `_application_context`, so the objects of a chart that name `.Release.Namespace` and those that name none agree.
- **The caller says that another check lints the charts.** `--no-charts` is that statement. The default renders every source, and the output of `--no-charts` names each chart source that the run did not lint.
- **Chart renders only.** A path build reads as before. #7899 holds the path folder with no kustomization.

## Rejected alternatives
- **Read the exceptions of `.kube-linter-charts.yaml` in the product.** The Non-Goals of `openspec/changes/archive/2026-11-29-6106-lint-helm-charts/design.md` leave chart lint exceptions to the environment repository ("owned by `dan-petty/homelab#309`"). The product would copy `apply_exceptions`, with its failures of a stale exception and of an exception with no reason, from 155 lines of chart code in `scripts/k8s-checks.py` of dan-petty/homelab, and would define the file format of one repository. The run would also stay near its limit of 300 s (#7900): homelab leaves the CustomResourceDefinitions out of its lint (`render_objects`). Homelab could delete its `charts` command only after the product held all of this.
- **Lint the path sources only by default, with `--charts` to add the charts.** It reverses the requirement "The lint of the environment tree reads the build of each path source" of `openspec/specs/k8s-lint/spec.md`: a tree with no other chart check would lose its chart lint with no change of its own.
- **Leave out the charts when the tree holds `.kube-linter-charts.yaml`.** The product would guess at the layout of one repository, and a file in the tree would turn a check off.
- **The `namespace` field of the kustomization.** It overrides each namespace: a probe with `kubectl kustomize` moved a RoleBinding of `kube-system`, and its `default` ServiceAccount subjects, to the destination.
- **Set the namespace in Python.** It needs a YAML loader that reads the YAML 1.1 value tag of a bare `=` (`_RenderLoader` of dan-petty/homelab) and a second writer of the render, for what the build does.
- **A second Kustomize build for each path source.** A folder with no kustomization that the lint passes today would fail it: `kubectl kustomize` answers "missing Resource metadata" for a YAML file that is no manifest, "may not add resource with an already registered id" for a duplicate object, and "missing metadata.name" for `generateName`.
