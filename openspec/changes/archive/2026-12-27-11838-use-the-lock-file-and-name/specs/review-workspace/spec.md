# Spec Delta

## ADDED Requirements

### Requirement: A review runs mypy against the reviewed repository main checkout
A review SHALL compare the `uv.lock` of the reviewed tree with the main checkout of the repository that holds the tree, and SHALL select the mypy interpreter from that main checkout. The review pipeline and a mypy scan without a given checkout SHALL both use that checkout.

#### Scenario: Workspace with two lock files
- **WHEN** a test makes a workspace folder with `AGENTS.md`, `.git` and its own `uv.lock` and a clone at `repos/owner/name` with a different `uv.lock` and a `.venv/bin/python`, and the review pipeline runs the mypy precondition check for the clone
- **THEN** the check compares the clone `uv.lock` with the clone main checkout, returns no `coverage_gap`, and selects the interpreter of the clone

#### Scenario: A mypy scan with no checkout given
- **WHEN** a test runs a mypy scan for the clone at `repos/owner/name` of that workspace with no checkout given
- **THEN** the scan compares the clone `uv.lock` with the clone main checkout, returns no `coverage_gap`, and selects the interpreter of the clone

### Requirement: Cited code names the repository that holds the cited file
`CitedCode.project` SHALL be the name of the main checkout of the repository that holds the cited file, in a clone under `repos/` of a workspace and in a linked worktree of that clone. A saved review SHALL record `CitedCode.file` relative to the root of the reviewed checkout, not to the workspace around it.

#### Scenario: Finding in a workspace clone
- **WHEN** a test saves a review of the clone at `repos/owner/name` of a workspace folder with `AGENTS.md` and `.git`
- **THEN** `CitedCode.project` of its finding is `name` and not the name of the workspace folder, and `CitedCode.file` is the path in the clone

#### Scenario: Finding in a linked worktree
- **WHEN** a test saves a review of a linked worktree of the clone at `repos/owner/name` of that workspace folder
- **THEN** `CitedCode.project` of its finding is `name`, and `CitedCode.file` is the path in the worktree
