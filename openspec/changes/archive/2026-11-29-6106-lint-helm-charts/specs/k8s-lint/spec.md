## MODIFIED Requirements

### Requirement: The lint of the environment tree reads the build of each path source
With no TARGET, `devops k8s lint` SHALL render each path source with Kustomize and each Helm chart source with `helm template --skip-tests` and the repository value files of the Argo CD Applications of the environment tree into `<application>-<index>.yaml` files in one folder that holds no other file. A source of the repository that holds the tree SHALL come from the checkout, and a source of another public repository SHALL be fetched at its revision.

#### Scenario: A chart source and a source of another repository
- **WHEN** an Application has a chart source with a value file, a path source of the repository, and a path source of another repository
- **THEN** `helm template` runs with the value file, the folder holds the builds of both path sources and the chart source, named for the Application and the place of each source, and the fetched repository and scratch chart files stay outside the linted folder

## ADDED Requirements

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
