## ADDED Requirements

### Requirement: The tree lint skips the CustomResourceDefinition documents
The `devops k8s lint` command with no TARGET SHALL remove each rendered document of kind CustomResourceDefinition from the renders folder before it starts kube-linter, when the config of the tree declares no custom check scoped to that kind.

#### Scenario: A render with one Deployment and one CustomResourceDefinition
- **WHEN** a test lints the tree through the fake tool executor, and the render of one source holds a Deployment and a CustomResourceDefinition
- **THEN** the kube-linter request names a folder that holds only the Deployment, and the command output holds the skipped count 1

### Requirement: The tree lint keeps the documents that the config checks
The `devops k8s lint` command MUST keep each rendered document of kind CustomResourceDefinition in the renders folder when the config of the tree declares a custom check whose scope object kinds name CustomResourceDefinition.

#### Scenario: A config with a CRD-scoped custom check
- **WHEN** a test lints a tree whose kube-linter config declares a custom check scoped to the kind CustomResourceDefinition
- **THEN** the kube-linter request names a folder that holds the CustomResourceDefinition document, and the skipped count is 0

### Requirement: A TARGET lint keeps the document that it names
The `devops k8s lint` command with a TARGET SHALL give kube-linter every document of that target and the default wall limit of 300 s.

#### Scenario: A TARGET folder with a CustomResourceDefinition
- **WHEN** a test lints a folder that holds one CustomResourceDefinition as TARGET
- **THEN** the kube-linter request names that folder, and its wall limit is 300.0 seconds

### Requirement: One kube-linter run for the whole tree
The `devops k8s lint` command with no TARGET MUST start one kube-linter process for all renders of the tree.

#### Scenario: Three rendered sources
- **WHEN** a test lints a tree whose three sources render three documents
- **THEN** the fake tool executor records one kube-linter request, and the folder of that request holds three files

### Requirement: The tree lint has its own wall limit
The `devops k8s lint` command with no TARGET SHALL give its kube-linter run a wall limit of 900 s.

#### Scenario: The wall limit of the tree run
- **WHEN** a test lints the tree through the fake tool executor
- **THEN** the wall limit of the kube-linter request is 900.0 seconds

### Requirement: A timeout names the limit and the tree
When the kube-linter run of the tree ends with a timeout, the `devops k8s lint` command MUST exit with code 1 and print a message that holds the wall limit and the root of the tree.

#### Scenario: The tree run times out
- **WHEN** the fake tool executor answers the kube-linter request of the tree with a timeout
- **THEN** the command exits 1, and its output holds the text timed out after 900 s and the root path of the tree

### Requirement: The tree lint reports the wall time and the skipped count
The `devops k8s lint` command with no TARGET SHALL print the count of skipped CustomResourceDefinition documents and the wall time of the kube-linter run.

#### Scenario: Two CRDs in three sources
- **WHEN** a test lints a tree whose three sources hold two CustomResourceDefinition documents
- **THEN** the command output holds the skipped count 2 and a wall-time line with the seconds of the run

### Requirement: Pending a person after the merge
The lint of the homelab tree MUST end inside its 900 s limit and record the time that the CustomResourceDefinitions take.

#### Scenario: Live check on the homelab tree
- **WHEN** after the merge, a person runs `uv run devops k8s lint --k8s-dir k8s` in dan-petty/homelab at a load average of 3 to 5
- **THEN** the command exits 0, its output holds a skipped count above zero and the wall time of the run, and the wall time is less than 120 s
