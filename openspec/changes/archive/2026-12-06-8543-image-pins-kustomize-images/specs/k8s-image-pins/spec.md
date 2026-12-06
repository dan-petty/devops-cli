## MODIFIED Requirements

### Requirement: The image pins are the images of the rendered Applications
`devops k8s image-pins` SHALL render each Argo CD Application of the environment tree (`--k8s-dir`, else the profile fact `kubernetes.dir`), a path source with `kubectl kustomize` (applying the `spec.source.kustomize.images` entries of its Application when present) and a chart source with `helm template --skip-tests` and the value files that its ref sources name, and SHALL take each `image` value of the rendered objects. It SHALL NOT resolve an image whose repository an `ImageUpdater` object names, or an image of a registry that only the cluster or the host reaches.

#### Scenario: A path Application and a chart Application
- **WHEN** a path Application's Deployment runs a Docker Hub image, an image that the chart's `ImageUpdater` names and an image of a `.svc` registry, and the chart renders a StatefulSet with a tab after a value
- **THEN** the pins are the Docker Hub image and the StatefulSet's image, the managed repository is listed apart, the `.svc` image is listed as local, and `helm template` runs with `--skip-tests`

#### Scenario: A path Application with `kustomize.images`
- **WHEN** a path Application's manifests name a placeholder image tag and `spec.source.kustomize.images` sets `<name>=<name>:<tag>@<digest>`
- **THEN** the path render applies `kustomize.images` through `kubectl kustomize` before collecting pins and reports the pinned `<name>:<tag>@<digest>` image without refusing the placeholder tag

#### Scenario: A chart that does not render
- **WHEN** `helm template` of a chart Application exits 1
- **THEN** the command stops with an `ImagePinError` that names the chart command and gives helm's error
