# review-workspace Specification

## Purpose
A review and its scanners take the workspace that they read from the command that starts them, never from the working directory of the process.

## Requirements

### Requirement: A review names a Kube-linter finding by the path of the manifest in its checkout
A review SHALL name the manifest of a Kube-linter finding by its path relative to the working tree that holds the manifest, whatever the directory that the command runs in. The finding SHALL be in the payload of the manifest.

#### Scenario: A review of a manifest in another checkout
- **WHEN** a review of a checkout scans its manifest `k8s/app.yaml`, and the command runs in a directory outside that checkout
- **THEN** the Kube-linter finding of the manifest is named `k8s/app.yaml:Deployment/app`, and it is in the payload of `k8s/app.yaml`

#### Scenario: A manifest that no checkout holds
- **WHEN** Kube-linter reports a manifest that no working tree holds
- **THEN** the finding names the manifest by its file name

### Requirement: The origin lookup names the repository of the root that its caller gives
`get_repo_origin_name` SHALL take the root of its repository from its caller, and SHALL name the repository by the origin remote of that root alone. A command that has no repository option SHALL give the root of the repository that holds its working directory. The PR review SHALL read the origin of the checkout that the command gives, not of the directory that the process runs in.

#### Scenario: A PR review with no repository
- **WHEN** the PR review gets no repository and a checkout whose origin is `example-org/app`, and the process runs in another checkout
- **THEN** it reads the pull request of `example-org/app`, and it reads the origin in the checkout that it got

#### Scenario: The check fallback with no repository
- **WHEN** `gh pr checks` fails, and `devops pr checks` gets no repository
- **THEN** it reads no check run through REST, and it exits 1 with the cause that gh gives

#### Scenario: A directory with no repository
- **WHEN** the lookup gets a directory that holds no repository, and `GITHUB_REPOSITORY` names a repository
- **THEN** it names no repository and starts no git

### Requirement: A review runs mypy against the reviewed repository main checkout
A review SHALL compare the `uv.lock` of the reviewed tree with the main checkout of the repository that holds the tree, and SHALL select the mypy interpreter from that main checkout. The review pipeline and a mypy scan without a given checkout SHALL both use that checkout.

#### Scenario: Workspace with two lock files
- **WHEN** a test makes a workspace folder with `AGENTS.md`, `.git` and its own `uv.lock` and a clone at `repos/owner/name` with a different `uv.lock` and a `.venv/bin/python`, and the review pipeline runs the mypy precondition check for the clone
- **THEN** the check compares the clone `uv.lock` with the clone main checkout, returns no `coverage_gap`, and selects the interpreter of the clone

#### Scenario: A mypy scan with no checkout given
- **WHEN** a test runs a mypy scan for the clone at `repos/owner/name` of that workspace with no checkout given
- **THEN** the scan compares the clone `uv.lock` with the clone main checkout, returns no `coverage_gap`, and selects the interpreter of the clone

### Requirement: Cited code names the repository that holds the cited file
`CitedCode.project` SHALL be the name of the main checkout of the repository that holds each cited file, and `CitedCode.file` SHALL be the path of the cited file relative to the root of that repository. A saved review SHALL resolve the repository root of each cited file separately, so findings in one workspace review can name different clones.

#### Scenario: Finding in a workspace clone
- **WHEN** a test saves a review of the clone at `repos/owner/name` of a workspace folder with `AGENTS.md` and `.git`
- **THEN** `CitedCode.project` of its finding is `name` and not the name of the workspace folder, and `CitedCode.file` is the path in the clone

#### Scenario: Finding in a workspace review
- **WHEN** a test saves a review whose target is a workspace folder with `AGENTS.md` and `.git` and a finding cites `repos/owner/name/runner.py:6` in the clone at `repos/owner/name`
- **THEN** `CitedCode.project` of its finding is `name` and `CitedCode.file` is `runner.py`

#### Scenario: Findings in two workspace clones
- **WHEN** a test saves a review whose target is a workspace folder with two clones under `repos/` and one finding cites a file in each clone
- **THEN** each finding records the repository name and the file path relative to the clone that holds its cited file

#### Scenario: Review of one repository
- **WHEN** a test saves a review whose target is one repository and a finding cites a file in that repository
- **THEN** `CitedCode.project` of its finding is the repository name and `CitedCode.file` is the path relative to the repository root

#### Scenario: Finding in a linked worktree
- **WHEN** a test saves a review of a linked worktree of the clone at `repos/owner/name` of that workspace folder
- **THEN** `CitedCode.project` of its finding is `name`, and `CitedCode.file` is the path in the worktree
