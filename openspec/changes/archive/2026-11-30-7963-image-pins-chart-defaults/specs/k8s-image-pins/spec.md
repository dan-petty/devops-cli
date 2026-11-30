## MODIFIED Requirements

### Requirement: A fixed tag with no digest fails
`devops k8s image-pins` SHALL fail when a third-party image names a tag and no `sha256` digest, unless it is an `ImageUpdater` / `--managed` exception, an image of a cluster-only registry, a chart default image, or an untagged image whose version comes from its object's `version` or `Plan.spec.version` field.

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

## ADDED Requirements

### Requirement: A chart default image passes by the chart version
An image with a tag that only chart sources render, and whose tag no value file of its source names, SHALL pass with no digest. The command SHALL resolve it by its tag and SHALL name it. A value names a tag as the tag or its start before `-`, with or with no `v`, or as the image with the tag.

#### Scenario: A chart default image
- **WHEN** a chart renders an image with a tag that no value file names
- **THEN** the command resolves the tag, exits 0 and names the image as fixed by the chart version

#### Scenario: A value names the tag
- **WHEN** a value file of the chart source names the tag of the image, and the image has no digest
- **THEN** the command refuses the image

#### Scenario: A path source names the image too
- **WHEN** a path source runs the image that a chart also chooses, with no digest
- **THEN** the command refuses the image and names each Application
