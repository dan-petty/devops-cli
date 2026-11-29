## ADDED Requirements

### Requirement: A fixed tag with no digest fails
`devops k8s image-pins` SHALL fail when a third-party image names a tag and no `sha256` digest, unless it is an `ImageUpdater` / `--managed` exception, an image of a cluster-only registry, or an untagged image whose version comes from its object's `version` or `Plan.spec.version` field.

#### Scenario: A fixed tag with no digest fails
- **WHEN** `devops k8s image-pins` runs on a tree whose Deployment names `example.com/team/app:1.2.3` and no digest
- **THEN** the command exits 1 before resolving any image, and its output names the image, its Application, and the missing digest without claiming the `latest` tag

#### Scenario: A tag with a digest passes
- **WHEN** `devops k8s image-pins` runs on a tree whose Deployment names `example.com/team/app:1.2.3@sha256:<digest>`
- **THEN** the command resolves the pin and exits 0

#### Scenario: An updater image is named, not refused
- **WHEN** `devops k8s image-pins --managed ghcr.io/example/service` runs on a tree whose Deployment names `ghcr.io/example/service` with no tag and no digest
- **THEN** the command exits 0 and lists the repository under the Image Updater / `--managed` exceptions

#### Scenario: A cluster-only registry image is named, not refused
- **WHEN** `devops k8s image-pins` runs on a tree whose Deployment names `registry.example.svc:5000/team/tool:1.0` with no digest
- **THEN** the command exits 0 and lists the image as a cluster-only registry image

### Requirement: One copy of each test digest
`tests/k8s/test_image_pins.py` SHALL read each `sha256` test digest from `tests/fixtures/image_pins/digests.yaml` and SHALL hold no `sha256:[0-9a-f]{64}` literal.

#### Scenario: Test sources hold no digest literal
- **WHEN** `tests/invariants/test_image_pin_digests.py` scans `tests/k8s/test_image_pins.py` for `sha256:[0-9a-f]{64}`
- **THEN** the invariant test passes with zero matches
