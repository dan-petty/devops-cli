# k8s-lint Specification

## Purpose
The `devops k8s lint` command audits a manifest or Helm chart with Kube-linter, reports what it found, and sets its exit code as the gate: a pass only when Kube-linter ran and found nothing.

## Requirements

### Requirement: A clean audit passes
The `devops k8s lint` command SHALL exit 0 and report a pass only when Kube-linter ran and reported no finding.

#### Scenario: Kube-linter runs and finds nothing
- **WHEN** `devops k8s lint <manifest>` runs and Kube-linter reports no finding
- **THEN** the command reports the audit passed and exits 0

### Requirement: Findings fail the audit
The `devops k8s lint` command SHALL exit non-zero and report the findings when Kube-linter ran and reported at least one finding.

#### Scenario: Kube-linter flags a misconfiguration
- **WHEN** `devops k8s lint <manifest>` runs and Kube-linter reports one or more findings
- **THEN** the command reports the findings, reports no pass, and exits non-zero

### Requirement: A scan that did not run fails the audit
The `devops k8s lint` command SHALL exit non-zero and say the scan did not run when Kube-linter did not run, and SHALL report no pass.

#### Scenario: Kube-linter is not on the path
- **WHEN** `devops k8s lint <manifest>` runs and Kube-linter is unavailable
- **THEN** the command says the scan did not run, reports no pass, and exits non-zero

### Requirement: The lint of the environment tree reads the build of each path source
With no TARGET, `devops k8s lint` SHALL render each path source into `<application>-<index>.yaml` files in one folder that holds no other file, a Kustomize source with Kustomize and a folder with no kustomization as the join of its YAML files. Unless the caller passes `--no-charts`, it SHALL render each chart source with `helm template --skip-tests` and the repository value files, from the checkout of the tree or, for another public repository, at its revision.

#### Scenario: A chart source and a source of another repository
- **WHEN** an Application has a chart source with a value file, a path source of the repository, and a path source of another repository
- **THEN** `helm template` runs with the value file, the folder holds the builds of both path sources and the chart source, named for the Application and the place of each source, and the fetched repository and scratch chart files stay outside the linted folder

#### Scenario: A path folder is read as its files
- **WHEN** an Application has a path source that is a folder with no kustomization that holds a ServiceAccount and a Deployment
- **THEN** the lint reads the objects of that folder as its files name them, and runs no `kubectl kustomize` build for that folder

### Requirement: The lint of the environment tree uses the config of the repository
With no TARGET, `devops k8s lint` SHALL lint the folder of the builds in one kube-linter run, with `--config` at the `.kube-linter.yaml` of the repository that holds the tree when that file exists. The command SHALL exit 1 on a finding, and when kube-linter did not run.

#### Scenario: The builds are linted with the config of the repository
- **WHEN** `devops k8s lint --k8s-dir <tree>` runs on a tree whose Application has one path source, and the repository holds `.kube-linter.yaml`
- **THEN** kube-linter reads one folder that holds only the build of that source, gets `--config` at that file, and a finding makes the command exit 1

#### Scenario: A repository with no config
- **WHEN** the repository that holds the tree has no `.kube-linter.yaml`
- **THEN** kube-linter gets no `--config` and runs its default checks

### Requirement: A lint needs a Kubernetes object and reads the config of its repository
`devops k8s lint` SHALL run kube-linter with `--fail-if-no-objects-found`, so that a TARGET or a build with no Kubernetes object fails. With a TARGET, it SHALL give `--config` at the `.kube-linter.yaml` of the repository that holds the TARGET when that file exists.

#### Scenario: A folder with no object
- **WHEN** `devops k8s lint <repository>/k8s/devops` runs and kube-linter reports that it found no object
- **THEN** the command exits 1, and kube-linter got `--fail-if-no-objects-found`

#### Scenario: The config of the repository of the target
- **WHEN** the repository of the TARGET holds `.kube-linter.yaml`
- **THEN** kube-linter gets `--config` at that file

### Requirement: Empty chart render fails the lint
`devops k8s lint` SHALL fail with non-zero exit status and a message stating that the chart render has no object when a Helm chart source renders no Kubernetes object.

#### Scenario: Empty chart render
- **WHEN** `devops k8s lint` runs on an environment tree whose chart source renders no object
- **THEN** the command exits non-zero and its output states that the chart render has no object

### Requirement: Product base lint keeps Kustomize-only scope
`devops k8s lint <target>` (such as `k8s/devops`) SHALL lint the target path directly without invoking `helm template`.

#### Scenario: Product base lint
- **WHEN** `devops k8s lint <repo>/k8s/devops` runs
- **THEN** `kube-linter` lints `k8s/devops` and zero `helm template` calls run

### Requirement: A path source render takes the destination namespace of its Application
With no TARGET, `devops k8s lint` SHALL give the namespace that the destination of an Application names, as Argo CD applies it, to each namespaced object of a chart render and of a Kustomize build of a path source that names no namespace, and to each built-in namespaced object of a path source that is a folder with no kustomization that names no namespace, and SHALL keep a namespace that an object names.

#### Scenario: An Application with a destination namespace
- **WHEN** `devops k8s lint` runs on a tree whose Application has the destination namespace `web`, a chart source, and a Kustomize path source with a ServiceAccount that names no namespace, a ServiceAccount of `kube-system` and a ClusterRole
- **THEN** kube-linter reads the first ServiceAccount and each namespaced chart object with no namespace in `web`, the second ServiceAccount in `kube-system`, and the ClusterRole with no namespace

#### Scenario: A destination with no namespace
- **WHEN** `devops k8s lint` runs on a tree whose Application has a destination that names no namespace
- **THEN** `helm template` runs with `--namespace default`, and kube-linter reads each object that names no namespace with none

#### Scenario: A path folder with no kustomization
- **WHEN** `devops k8s lint` runs on a tree whose Application has the destination namespace `web` and a path source that is a folder with no kustomization that holds a ServiceAccount and a NetworkPolicy that name no namespace, and the process double answers the function call with both objects in `web`
- **THEN** the file that the lint hands to kube-linter holds the ServiceAccount and the NetworkPolicy with `metadata.namespace: web`, and the lint runs no Kustomize build for that folder

#### Scenario: An object of a folder names another namespace
- **WHEN** `devops k8s lint` runs on a tree whose Application has the destination namespace `web` and a path source that is a folder with no kustomization that holds a ServiceAccount in namespace `other`
- **THEN** the file that the lint hands to kube-linter holds the ServiceAccount in `other`, and the lint makes no function call

### Requirement: A caller can leave out the chart sources
With no TARGET and with `--no-charts`, `devops k8s lint` SHALL render no chart source, SHALL lint the builds of the path sources, and SHALL name as `<application>/<chart>` each chart source that it did not lint.

#### Scenario: A tree whose charts another check lints
- **WHEN** `devops k8s lint --no-charts` runs on a tree whose Application has a chart source and a path source
- **THEN** no `helm` command runs, kube-linter reads only the build of the path source, and the output names the chart source

### Requirement: Retry the chart render of the lint path
The chart render that the security audit path runs SHALL use the same bounded retry of `helm template`.

#### Scenario: The lint render fails once with 618
- **WHEN** the process fake answers the first `helm template` of a chart source with exit 1 and the error `618 jwt:expired`, and the next with exit 0 and a manifest, and `devops k8s lint` runs
- **THEN** the command exits 0 and the process fake recorded two `helm template` calls for that chart source

### Requirement: A folder path source sends only its unnamed manifests to the namespace function
With a destination namespace, the lint MUST send to the `set-namespace` function of the KRM function catalog each YAML document of a path source that is a folder with no kustomization, that holds `apiVersion` and `kind` and names no namespace, as one item each, and MUST keep every other document of the folder as the file holds it, in its place.

#### Scenario: A mixed folder
- **WHEN** The lint renders an Application with the destination namespace `web` and a path source that is a folder with no kustomization that holds a ServiceAccount with no namespace, a ServiceAccount of `kube-system`, and a YAML file with no `apiVersion` and no `kind`
- **THEN** the process double records one function call whose `ResourceList` holds only the first ServiceAccount, with the function config namespace `web`, and the render holds the second ServiceAccount and the YAML file unchanged and the first ServiceAccount as the function answered it

#### Scenario: Duplicate ids and generateName
- **WHEN** The lint renders a folder path source that holds two ConfigMaps with one name and no namespace and a Pod with `generateName` and no name
- **THEN** the `ResourceList` of the function call holds three items, and the render holds all three objects

#### Scenario: An object that names a namespace never reaches the function
- **WHEN** The lint renders a folder path source with a ServiceAccount of `kube-system` and the process double rewrites each item that it gets to `web`
- **THEN** the `ResourceList` of the call holds no item of `kube-system`, and the render holds that ServiceAccount in `kube-system`

#### Scenario: The function answers in another order
- **WHEN** The function answers the items sorted by kind and name, not in the order that it got them
- **THEN** the render holds the objects in the order of the files of the folder, and holds no index annotation

### Requirement: No destination namespace makes no function call
The lint MUST make no function call and MUST add no namespace to a path source that is a folder with no kustomization when the destination of its Application names no namespace, or when no document of the folder needs one.

#### Scenario: An empty destination namespace
- **WHEN** The lint renders an Application whose destination names no namespace and a folder path source that holds a ServiceAccount with no namespace
- **THEN** the process double records no container call, and the render holds the ServiceAccount with no namespace field

### Requirement: The namespace function runs pinned, isolated and checked
The lint SHALL run the `set-namespace` function as a container of an image that a digest names, with no network, a read-only root file system and no capability, through the first of `docker` and `podman` that `PATH` holds, and MUST raise an `ImagePinError` that names the command and its error output when no engine is on `PATH`, when the call exits non-zero, or when the answer holds a result of severity `error`.

#### Scenario: The function image
- **WHEN** The lint runs the function for a folder path source
- **THEN** the recorded command is the engine `run` with `--rm`, `-i`, `--network none`, `--read-only` and `--cap-drop all` and an image reference that names a digest, and the `ResourceList` goes to its standard input

#### Scenario: No container engine
- **WHEN** The lint renders a folder path source that needs a namespace and `PATH` holds neither `docker` nor `podman`
- **THEN** the lint raises an `ImagePinError` that names both programs

#### Scenario: The function fails
- **WHEN** The function call exits with code 1 and an error output
- **THEN** the lint raises an `ImagePinError` that holds the command and that error output

### Requirement: A folder path source keeps the objects that the function would change
The lint MUST NOT send a Namespace or a ClusterRoleBinding to the `set-namespace` function: the function renames a Namespace to the namespace of its config and gives that namespace to the subjects of a ClusterRoleBinding, and Argo CD does neither. A `metadata.annotations` key with a null value counts as an empty mapping.

#### Scenario: A Namespace and a ClusterRoleBinding stay out
- **WHEN** The lint renders a folder path source that holds a Namespace `team`, a ClusterRoleBinding with a ServiceAccount subject in `team`, and a ServiceAccount with no namespace, and the process double answers as the real function does
- **THEN** the `ResourceList` of the call holds only the ServiceAccount, and the render holds the Namespace `team` and the subject in `team` unchanged

#### Scenario: A cluster role in a mixed folder
- **WHEN** The lint renders a folder path source that holds a ServiceAccount with no namespace and a ClusterRole
- **THEN** the render holds the ServiceAccount in the destination namespace and the ClusterRole with no namespace

#### Scenario: Null annotations
- **WHEN** The lint renders a folder path source that holds a ServiceAccount whose `metadata.annotations` has no value
- **THEN** the `ResourceList` of the call holds that ServiceAccount, and the render holds it with the destination namespace

### Requirement: A folder path source reads the scope of a custom kind from its CRD
The lint SHALL read `spec.group`, `spec.names.kind` and `spec.scope` of each CRD in the folder, give the destination namespace itself to a custom resource of a `Namespaced` kind without a function call, and leave a custom resource of a `Cluster` kind, or of a kind with no CRD in the folder, without a namespace.

#### Scenario: A namespaced custom kind
- **WHEN** The lint renders a folder path source that holds a CRD with `spec.scope: Namespaced` and a custom resource of its kind with no namespace, and the destination namespace is `web`
- **THEN** the render holds the custom resource with `metadata.namespace: web`, and the `ResourceList` of the function call, if any, does not hold it, and `uv run pytest tests/k8s/test_image_pins.py -k custom_kind` passes

#### Scenario: A cluster-scoped custom kind and a custom kind with no CRD
- **WHEN** The lint renders a folder path source that holds a CRD with `spec.scope: Cluster` and a custom resource of its kind, or a custom resource whose kind no CRD in the folder defines
- **THEN** the render holds the custom resource with no `metadata.namespace`, and `uv run pytest tests/k8s/test_image_pins.py -k custom_kind` passes
