# k8s-image-pins Specification

## Purpose
Before a merge, each image that an Argo CD Application of the repository pins resolves in its registry, so a wrong tag fails the pull request and not the sync.

## Requirements

### Requirement: The image pins are the images of the rendered Applications
`devops k8s image-pins` SHALL render each Argo CD Application of the environment tree, a path source with `kubectl kustomize` (applying its `kustomize.images`) and a chart source with `helm template --skip-tests` and its ref value files, and SHALL collect each `image` value. It SHALL NOT resolve an `ImageUpdater` repository or a cluster-local registry.

#### Scenario: A path Application and a chart Application
- **WHEN** a path Application's Deployment runs a Docker Hub image, an image that the chart's `ImageUpdater` names and an image of a `.svc` registry, and the chart renders a StatefulSet with a tab after a value
- **THEN** the pins are the Docker Hub image and the StatefulSet's image, the managed repository is listed apart, the `.svc` image is listed as local, and `helm template` runs with `--skip-tests`

#### Scenario: A path Application with `kustomize.images`
- **WHEN** a path Application's manifests name a placeholder image tag and `spec.source.kustomize.images` sets `<name>=<name>:<tag>@<digest>`
- **THEN** the path render applies `kustomize.images` through `kubectl kustomize` before collecting pins and reports the pinned `<name>:<tag>@<digest>` image without refusing the placeholder tag

#### Scenario: A chart that does not render
- **WHEN** `helm template` of a chart Application exits 1
- **THEN** the command stops with an `ImagePinError` that names the chart command and gives helm's error

### Requirement: Each pin resolves in its registry as an anonymous client
The command SHALL resolve each pinned image once with a HEAD request of its manifest, through the HTTP client of the project at the public egress level, as an anonymous client that sends no stored credential. It SHALL exit 1 when an image does not resolve, naming the image, its Applications, its registry and the error of the resolver.

#### Scenario: A tag that its registry does not hold
- **WHEN** the registry answers the HEAD of a pinned image with 404
- **THEN** the command exits 1 and names the image, its Application, its registry and the error line `The registry gives no manifest for <image> (HTTP 404).`

#### Scenario: Each pin resolves
- **WHEN** each pinned image resolves to a digest
- **THEN** the command exits 0 and reports the number of resolved images

#### Scenario: A Docker Hub name
- **WHEN** the pins are `nginx:1.27`, `valkey/valkey:9.1.2-alpine` and `docker.io/traefik:v3.7.16`
- **THEN** the HEAD requests go to the host `registry-1.docker.io` for the repositories `library/nginx`, `valkey/valkey` and `library/traefik`, no request goes to the host `docker.io`, and the registry column shows `docker.io`

#### Scenario: A registry that asks for a token
- **WHEN** the registry answers the first HEAD with 401 and a Bearer challenge
- **THEN** the client sends one token request to the realm of the challenge with no credential, sends the HEAD again with the token, and the image resolves

#### Scenario: A reference with a digest
- **WHEN** a pinned image is `ghcr.io/example/app:1.0@sha256:<digest>`
- **THEN** the HEAD goes to the manifest of that digest, and the image resolves to it

#### Scenario: A registry that refuses an anonymous client
- **WHEN** the token endpoint of the registry answers 401
- **THEN** the command exits 1 and the error line says that reading the image needs credentials

#### Scenario: A manifest read sends no GET
- **WHEN** the command resolves its pins
- **THEN** each request to a manifest is a HEAD

### Requirement: A dry run renders and resolves nothing
`devops k8s image-pins --dry-run` SHALL start no render, no fetch, and no resolve, SHALL send no request, SHALL print each planned `git` fetch command of another repository through the shared planned-command message before the resolution preview line, and SHALL name the request that a run sends for each image.

#### Scenario: A dry run
- **WHEN** a person runs `devops k8s image-pins --dry-run`
- **THEN** no request reaches a registry and the output names `HEAD https://<registry>/v2/<repository>/manifests/<reference>`

#### Scenario: One source of another repository
- **WHEN** a person runs `devops k8s image-pins --k8s-dir <tree>/k8s --dry-run` on a tree whose Application names `https://github.com/example/product` at `main`
- **THEN** the output prints a planned command line that names `git`, `fetch`, and `https://github.com/example/product` before the resolve-request preview line, prints each planned chart command once, and runs no `fetch`, `helm`, or `kustomize` subprocess

#### Scenario: A tree with no source of another repository
- **WHEN** a person runs `devops k8s image-pins --dry-run` on a tree whose Applications name only the origin
- **THEN** the output prints no line with `fetch`

### Requirement: The CI job checks a pull request that changes the pins
The job `image-pins` of `.github/workflows/image-pins.yml` SHALL run `devops k8s image-pins k8s/devops` with `--managed` for each image of devops-cli, with read-only permissions and the kubectl of the devtools image. The workflow SHALL run only for a pull request or a push to `main` that changes `k8s/devops/`, a module of the command, `.devcontainer/Dockerfile`, `.github/actions/devtools-commands` or the workflow file.

#### Scenario: The job's steps
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` checks `image-pins.yml`, and the live check reads the log of the `Image Pins` job of a pull request
- **THEN** the check passes, the job has the permission `contents: read`, the step `Copy kubectl from the devtools image` restores or builds kubectl, the step `Put kubectl on PATH` puts it first on the path, and the last step runs `uv run devops k8s image-pins k8s/devops` with `--managed` for the Service, runner and MCP server images

#### Scenario: A pull request that changes no pin
- **WHEN** a pull request changes only `README.md`
- **THEN** the `paths` filter starts no run of the workflow

### Requirement: An image on the latest tag fails the check
The command SHALL refuse each rendered image that names no digest, and names the `latest` tag or no tag, unless an `ImageUpdater` object names its repository. It SHALL exit 1 before it resolves any image, and SHALL name each refused image and its Applications.

#### Scenario: The latest tag or no tag
- **WHEN** an image names `latest` or no tag, and no digest
- **THEN** it names `latest`; an image with a version tag, or with a digest, does not

#### Scenario: A path Application names latest images
- **WHEN** a path Application's Deployment runs an image with the tag `latest`, an untagged image, an untagged image that the chart's `ImageUpdater` names, and a `latest` image of a `.svc` registry
- **THEN** the `latest` images are the tagged one, the untagged one and the `.svc` one, and none of them is a pin

#### Scenario: A value file sets the latest tag
- **WHEN** the chart's render names `quay.io/example/alertmanager:latest`
- **THEN** that image is a `latest` image of the chart's Application, and not a pin

#### Scenario: The command refuses a latest image
- **WHEN** an Application names `example/app:latest`
- **THEN** the command exits 1, names the image and its Application, and resolves no image

### Requirement: A source of another public repository is fetched at its revision
A git source that does not name the origin of the repository that holds the tree SHALL be fetched once for each repository and revision, at its `targetRevision`, with a shallow `git fetch` that reads the URL and the revision after `--end-of-options`. A path source SHALL render from the fetched folder, and a value file `$<ref>/<path>` SHALL name `<path>` in the folder of the source with that ref. Only an `https` repository SHALL be fetched, and a dry run SHALL fetch nothing.

#### Scenario: The product base of another repository and a second ref
- **WHEN** the Application `devops` names the path `k8s/devops` of another public repository at `main`, and the Application `monitoring` has a `values` ref on the origin and a `product` ref on the other repository
- **THEN** the other repository is fetched once at `main`, the image of its Deployment is a pin of `devops`, and `helm template` reads the first value file from the checkout and the second from the fetched folder

#### Scenario: A source that is not an https repository
- **WHEN** a path source names `file:///srv/product`
- **THEN** the command stops with an `ApplicationSourceError` and starts no fetch

#### Scenario: A dry run of another repository
- **WHEN** `collect_image_pins` runs under a dry run with a path source of another repository
- **THEN** the planned commands hold the fetch of that repository at its revision, and no fetch starts

### Requirement: The Argo CD gate reads the sources of another repository
The Argo CD gate (`check_argocd_gate`) SHALL check the Applications of an environment tree, and SHALL read each git source and each `$<ref>` value file as `devops k8s image-pins` reads them. A fetch that fails SHALL fail the Application and name the repository, the revision and git's error.

#### Scenario: The gate builds the sources of another repository
- **WHEN** the gate checks a tree whose Application `devops` names another repository and whose Application `prometheus` has two refs
- **THEN** the gate fetches the other repository once and passes

#### Scenario: A fetch that fails
- **WHEN** git refuses the fetch of the other repository
- **THEN** the gate fails the Application with `The fetch of <repository> at main failed:` and git's error

### Requirement: A kustomization folder renders in place of the Applications
`devops k8s image-pins <folder>` SHALL build the kustomization folder `<folder>`, such as the product base `k8s/devops`, as a path source of an Application builds, and SHALL check and resolve its images with the folder as the name of the Application. It SHALL read no environment tree. A folder holds no `ImageUpdater` object, so the option `--managed <repository>` SHALL name a repository whose tag the deploy sets: the command SHALL NOT refuse or resolve its images, and SHALL name the repository.

#### Scenario: The product base alone
- **WHEN** `devops k8s image-pins k8s/devops` runs, and the registry holds the image of its Deployment
- **THEN** the command exits 0 and names the folder as the Application of the image

#### Scenario: An image whose tag the deploy sets
- **WHEN** the Deployment of the folder names `ghcr.io/example/service` with no tag, and `devops k8s image-pins <folder>` runs once with no option and once with `--managed ghcr.io/example/service`
- **THEN** the first run exits 1, and the second exits 0, sends no request to a registry and names the repository

### Requirement: A check that read no image fails
`devops k8s image-pins`, of a folder or of the environment tree, SHALL exit non-zero when the renders name no image, also with `--managed`. A dry run renders nothing and counts no image.

#### Scenario: A build with no image
- **WHEN** `devops k8s image-pins <folder> --managed ghcr.io/example/product` runs and `kubectl kustomize` gives no object
- **THEN** the command exits non-zero and says that the renders name no image

### Requirement: A chart of an OCI registry renders by its OCI reference
`devops k8s image-pins` SHALL render a chart source whose `repoURL` has no `//` part, which is a path of an OCI registry, with `helm template <release> oci://<repoURL>/<chart>` and no `--repo`. The version, the namespace, `--skip-tests` and the value files SHALL be those of a chart source of an `http` or `https` chart repository, which SHALL render with the chart name and `--repo <repoURL>`. It SHALL take each `image` value of each render.

#### Scenario: A chart of an OCI registry
- **WHEN** the chart source of an Application names the `repoURL` `registry.example.com/charts` or `registry.example.com:5000/charts`, the chart `example` at `1.2.3`, and a value file of a ref source
- **THEN** `helm template` runs with the chart reference `oci://<repoURL>/example`, `--version 1.2.3`, the namespace, `--skip-tests` and the value file, with no `--repo`, and the image of the render is a pin of the Application

#### Scenario: A chart of an OCI registry that does not render
- **WHEN** `helm template` of such a chart source exits 1
- **THEN** the command stops with an `ImagePinError` that names the chart command and gives the error of Helm

#### Scenario: A dry run of a chart of an OCI registry
- **WHEN** a dry run reads a tree with such a chart source
- **THEN** the `helm template` command with the `oci://` reference is a planned command of the run, which the process runner prints and does not start, and the image of the chart is no pin of the run

### Requirement: The Argo CD gate reads a plain equals of a path build as a string
The Argo CD gate (`check_argocd_gate`) SHALL load the Kustomize build of a path source with the shared safe loader, which reads a plain scalar `=` as the string `"="`, as Kubernetes reads it.

#### Scenario: A path source builds a CRD with a plain equals
- **WHEN** the path source of an Application builds a CustomResourceDefinition whose enum lists `- =` and `- =~`
- **THEN** the gate passes and names the Application as built

### Requirement: An untagged image of a Plan takes the version of the Plan
For an object with `apiVersion: upgrade.cattle.io/v1` and `kind: Plan` that sets `spec.version`, the check SHALL read the image of `spec.prepare` or `spec.upgrade` that names no tag and no digest as `<image>:<version>`, where `<version>` is `spec.version` with each `+` replaced by `-`, as system-upgrade-controller pulls it. An image that names a tag or a digest SHALL keep it. A Plan that sets no `spec.version` SHALL give its images no tag.

#### Scenario: A Plan with a version
- **WHEN** a kustomization folder holds a Plan with `spec.version: v1.37.2+k3s1` and the untagged `prepare` and `upgrade` image `rancher/k3s-upgrade`, and the registry holds `rancher/k3s-upgrade:v1.37.2-k3s1`
- **THEN** `devops k8s image-pins <folder>` resolves the pin `rancher/k3s-upgrade:v1.37.2-k3s1` and exits 0

#### Scenario: A Plan with a channel and no version
- **WHEN** the Plan sets `spec.channel` and no `spec.version`
- **THEN** the image `rancher/k3s-upgrade` names `latest`, and `devops k8s image-pins <folder>` exits 1 and sends no request

#### Scenario: A Plan image with its own tag or digest
- **WHEN** the Plan sets `spec.version`, its `prepare` image names a tag and its `upgrade` image names a digest
- **THEN** each image keeps its own tag or digest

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

### Requirement: One copy of each test digest
`tests/k8s/test_image_pins.py` SHALL read each `sha256` test digest from `tests/fixtures/image_pins/digests.yaml` and SHALL hold no `sha256:[0-9a-f]{64}` literal.

#### Scenario: Test sources hold no digest literal
- **WHEN** `tests/invariants/test_image_pin_digests.py` scans `tests/k8s/test_image_pins.py` for `sha256:[0-9a-f]{64}`
- **THEN** the invariant test passes with zero matches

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

### Requirement: The image pin renders follow the worker count
The functions `write_application_renders` and `collect_image_pins` MUST use `render_worker_count()` as the `max_workers` value of their thread pools. The function `resolve_image_pins` MUST use 8 workers for any CPU count, because each resolve waits on a registry.

#### Scenario: Image pin pool sizes
- **WHEN** The test patches `devops_cli.k8s.image_pins.render_worker_count` to return 2, records the size of each thread pool of the module, and runs `collect_image_pins`, `write_application_renders` and `resolve_image_pins`.
- **THEN** The recorded sizes are 2, 2 and 8.

### Requirement: Retry a chart render after a temporary download failure
The chart render SHALL run its `helm template` command again when the process exits non-zero and its error names a temporary download failure.

#### Scenario: The first render fails with 618 and the next render succeeds
- **WHEN** the process fake answers the first `helm template` of a chart source with exit 1 and the error `618 jwt:expired`, and the next with exit 0 and a manifest, and `devops k8s image-pins` runs
- **THEN** the command exits 0 and the process fake recorded two `helm template` calls for that chart source

### Requirement: Bound the number of attempts
The chart render MUST make no more than 3 `helm template` attempts for one chart source.

#### Scenario: Each render fails with 618
- **WHEN** the process fake answers each `helm template` of a chart source with exit 1 and the error `618 jwt:expired`, and `devops k8s image-pins` runs
- **THEN** the process fake recorded exactly 3 `helm template` calls for that chart source and the command exits non-zero

### Requirement: Report the chart and the status when every attempt fails
The command MUST stop with an error that names the chart and the HTTP status when each attempt of the render fails.

#### Scenario: The chart fails each time
- **WHEN** the process fake answers each `helm template` of the chart source `example` with exit 1 and the error `618 jwt:expired`, and `devops k8s image-pins` runs
- **THEN** the command exits non-zero and its error text holds `example` and `618`

### Requirement: Do not retry a permanent failure
The chart render MUST make one attempt when the error of `helm template` does not name a temporary download failure.

#### Scenario: helm reports a chart that is not found
- **WHEN** the process fake answers `helm template` with exit 1 and the error `chart example 1.2.3 not found`, and `devops k8s image-pins` runs
- **THEN** the process fake recorded one `helm template` call for that chart source and the command exits non-zero

### Requirement: Inline Helm values and parameters rendering
The chart command builder SHALL write non-empty `helm.valuesObject` (serialized as YAML) or `helm.values` text to `<render-dir>/values.yaml`, pass `--values <path>` after any `helm.valueFiles` `--values` flags, and append each `helm.parameters` entry after inline values using `--set-string` when `forceString` is true and `--set` otherwise. If both `helm.values` and `helm.valuesObject` are set on a chart source, it SHALL raise `ImagePinError` naming the Application and `valuesObject`.

#### Scenario: Chart source with valuesObject and parameters
- **WHEN** an Application `demo` chart source sets `helm.valuesObject` to `{replicaCount: 2}` and `helm.parameters` with `image.tag` (`forceString: true`) and `replicaCount` (`forceString` false)
- **THEN** the `helm template` argv places the inline `--values` after `valueFiles` and ends with `--set-string image.tag=1.2.3 --set replicaCount=2`, while an image tag named in inline values or parameters counts as named by `_value_file_texts` and `_names_tag`

#### Scenario: Chart source setting both values and valuesObject
- **WHEN** an Application `demo` chart source sets both `helm.values` and `helm.valuesObject`
- **THEN** `collect_image_pins` raises `ImagePinError` whose message names `demo` and `valuesObject`
