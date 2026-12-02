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
With no TARGET, `devops k8s lint` SHALL render each path source with Kustomize and, unless the caller passes `--no-charts`, each Helm chart source with `helm template --skip-tests` and the repository value files of the Argo CD Applications of the environment tree into `<application>-<index>.yaml` files in one folder that holds no other file. A source of the repository that holds the tree SHALL come from the checkout, and a source of another public repository SHALL be fetched at its revision.

#### Scenario: A chart source and a source of another repository
- **WHEN** an Application has a chart source with a value file, a path source of the repository, and a path source of another repository
- **THEN** `helm template` runs with the value file, the folder holds the builds of both path sources and the chart source, named for the Application and the place of each source, and the fetched repository and scratch chart files stay outside the linted folder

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

### Requirement: A Kustomize render takes the destination namespace of its Application
With no TARGET, `devops k8s lint` SHALL give each namespaced object of a chart render, and of a Kustomize build of a path source, that names no namespace the namespace that the destination of its Application names, as Argo CD applies it, and SHALL keep a namespace that an object names.

#### Scenario: An Application with a destination namespace
- **WHEN** `devops k8s lint` runs on a tree whose Application has the destination namespace `web`, a chart source, and a Kustomize path source with a ServiceAccount that names no namespace, a ServiceAccount of `kube-system` and a ClusterRole
- **THEN** kube-linter reads the first ServiceAccount and each namespaced chart object with no namespace in `web`, the second ServiceAccount in `kube-system`, and the ClusterRole with no namespace

#### Scenario: A destination with no namespace
- **WHEN** `devops k8s lint` runs on a tree whose Application has a destination that names no namespace
- **THEN** `helm template` runs with `--namespace default`, and kube-linter reads each object that names no namespace with none

#### Scenario: A path folder with no kustomization
- **WHEN** `devops k8s lint` runs on a tree whose path source is a folder with no kustomization
- **THEN** kube-linter reads the objects of that folder as its files name them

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
