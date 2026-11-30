## MODIFIED Requirements

### Requirement: The lint of the environment tree reads the build of each path source
With no TARGET, `devops k8s lint` SHALL render each path source with Kustomize and, unless the caller passes `--no-charts`, each Helm chart source with `helm template --skip-tests` and the repository value files of the Argo CD Applications of the environment tree into `<application>-<index>.yaml` files in one folder that holds no other file. A source of the repository that holds the tree SHALL come from the checkout, and a source of another public repository SHALL be fetched at its revision.

#### Scenario: A chart source and a source of another repository
- **WHEN** an Application has a chart source with a value file, a path source of the repository, and a path source of another repository
- **THEN** `helm template` runs with the value file, the folder holds the builds of both path sources and the chart source, named for the Application and the place of each source, and the fetched repository and scratch chart files stay outside the linted folder

## ADDED Requirements

### Requirement: A chart render takes the destination namespace of its Application
With no TARGET, `devops k8s lint` SHALL give each namespaced object of a chart render that names no namespace the destination namespace of its Application, as Argo CD applies it, and SHALL keep a namespace that an object names.

#### Scenario: An Application with a destination namespace
- **WHEN** `devops k8s lint` runs on a tree whose Application has a destination namespace and a chart source
- **THEN** kube-linter reads the output of a `kubectl kustomize` build of the chart render whose NamespaceTransformer sets that namespace only on an object that names none

### Requirement: A caller can leave out the chart sources
With no TARGET and with `--no-charts`, `devops k8s lint` SHALL render no chart source, SHALL lint the builds of the path sources, and SHALL name as `<application>/<chart>` each chart source that it did not lint.

#### Scenario: A tree whose charts another check lints
- **WHEN** `devops k8s lint --no-charts` runs on a tree whose Application has a chart source and a path source
- **THEN** no `helm` command runs, kube-linter reads only the build of the path source, and the output names the chart source
