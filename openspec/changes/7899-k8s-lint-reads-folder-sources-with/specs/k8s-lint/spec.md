## ADDED Requirements

### Requirement: A cluster-scoped kind of a folder path source gets no namespace
The lint MUST NOT give a namespace to a cluster-scoped kind of a path source that is a folder with no kustomization.

#### Scenario: A ClusterRole in a folder path source
- **WHEN** The lint renders an Application with the destination namespace `web` and a path source that is a folder with no kustomization that holds a ClusterRole with no namespace
- **THEN** The render holds the ClusterRole with no namespace field

### Requirement: A YAML document of a folder path source that is no manifest stays unchanged
The lint MUST leave a YAML document of a path source that is a folder with no kustomization unchanged when it holds no `apiVersion` or no `kind`.

#### Scenario: A YAML file with no manifest fields
- **WHEN** The lint renders a folder path source that holds a YAML file with no `apiVersion` and no `kind` and a ServiceAccount with no namespace
- **THEN** The render holds the text of that file unchanged, the ServiceAccount takes the destination namespace, and `kpt fn eval` reads no document of that file

### Requirement: A folder path source with duplicate ids and generateName
The lint MUST process a path source that is a folder with no kustomization that holds two objects with one kind, namespace and name, and an object with `generateName`.

#### Scenario: Two ConfigMaps of one name and a Pod with generateName
- **WHEN** The lint renders a folder path source that holds two ConfigMaps with one name and no namespace and a Pod with `generateName`
- **THEN** The render holds both ConfigMaps and the Pod, each in the destination namespace

### Requirement: No destination namespace leaves a folder path source unchanged
The lint MUST make no `kpt` call and MUST add no namespace to a path source that is a folder with no kustomization when the destination of its Application names no namespace.

#### Scenario: An empty destination namespace
- **WHEN** The lint renders an Application whose destination names no namespace and a path source that is a folder with no kustomization that holds a ServiceAccount with no namespace
- **THEN** The render holds the ServiceAccount with no namespace field, and the lint makes no `kpt` call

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
- **WHEN** `devops k8s lint` runs on a tree whose Application has the destination namespace `web` and a path source that is a folder with no kustomization that holds a ServiceAccount that names no namespace
- **THEN** kube-linter reads the ServiceAccount in `web`, and the lint runs no Kustomize build for that folder

#### Scenario: An object of a folder names another namespace
- **WHEN** `devops k8s lint` runs on a tree whose Application has the destination namespace `web` and a path source that is a folder with no kustomization that holds a ServiceAccount in namespace `other`
- **THEN** kube-linter reads the ServiceAccount in `other`, and the lint sends no document that names a namespace to `kpt fn eval`

#### Scenario: A NetworkPolicy of a folder path source
- **WHEN** `devops k8s lint` runs on a tree whose Application has the destination namespace `web` and a path source that is a folder with no kustomization that holds a NetworkPolicy that names no namespace
- **THEN** kube-linter reads the NetworkPolicy in `web`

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
