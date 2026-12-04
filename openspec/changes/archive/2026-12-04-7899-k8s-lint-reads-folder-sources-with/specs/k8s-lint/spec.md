## ADDED Requirements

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

## MODIFIED Requirements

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

### Requirement: The lint of the environment tree reads the build of each path source
With no TARGET, `devops k8s lint` SHALL render each path source into `<application>-<index>.yaml` files in one folder that holds no other file, a Kustomize source with Kustomize and a folder with no kustomization as the join of its YAML files. Unless the caller passes `--no-charts`, it SHALL render each chart source with `helm template --skip-tests` and the repository value files, from the checkout of the tree or, for another public repository, at its revision.

#### Scenario: A chart source and a source of another repository
- **WHEN** an Application has a chart source with a value file, a path source of the repository, and a path source of another repository
- **THEN** `helm template` runs with the value file, the folder holds the builds of both path sources and the chart source, named for the Application and the place of each source, and the fetched repository and scratch chart files stay outside the linted folder

#### Scenario: A path folder is read as its files
- **WHEN** an Application has a path source that is a folder with no kustomization that holds a ServiceAccount and a Deployment
- **THEN** the lint reads the objects of that folder as its files name them, and runs no `kubectl kustomize` build for that folder

## RENAMED Requirements

- FROM: `### Requirement: A Kustomize render takes the destination namespace of its Application`
- TO: `### Requirement: A path source render takes the destination namespace of its Application`
