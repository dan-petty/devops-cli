# test-host-path-guard Specification

## Purpose
The roots that the host path guard of the test harness allows a test to open. The guard fails a test that opens a file outside the checkout, the temporary directory and the interpreter, so a test run in a linked git worktree needs the git directory of that worktree.

## Requirements

### Requirement: A linked worktree may read its git directory
The host path guard SHALL allow a read of the files under the common git directory of a linked worktree, which hold the `HEAD` file of the git directory of the worktree.

#### Scenario: HEAD of a linked worktree
- **WHEN** the allowed roots are built for a linked worktree whose common git directory lies outside it, and the path is `<common dir>/worktrees/<name>/HEAD`
- **THEN** the guard allows the path

#### Scenario: A file outside the git directory
- **WHEN** the allowed roots are built for the same worktree and the path is a file of the main checkout outside its `.git` directory
- **THEN** the guard does not allow the path

### Requirement: No git process finds the common git directory
The host path guard SHALL find the common git directory without a `git` process.

#### Scenario: No process starts
- **WHEN** the allowed roots are built for a linked worktree in a test that has the process fake
- **THEN** the process fake records no call

### Requirement: Another checkout adds no git directory
The host path guard SHALL add no git directory root for a checkout whose `.git` is a directory or points to the git directory of a submodule.

#### Scenario: A plain checkout and a submodule
- **WHEN** the allowed roots are built for a checkout with a `.git` directory, and for a submodule whose `.git` file names a module directory
- **THEN** the roots of each hold the checkout directory only

### Requirement: The guard allows the system mime table
The host path guard SHALL allow a read of `/etc/mime.types`, which `mimetypes` reads at the first lookup of a process, and SHALL keep the refusal of other files outside the allowed roots.

#### Scenario: First mime lookup of a process
- **WHEN** a test resets the state of `mimetypes` and looks up the type of `example.py`
- **THEN** the guard allows the read of `/etc/mime.types` and the lookup gives `text/x-python`

#### Scenario: Another system file
- **WHEN** a test opens a file outside the checkout, the temporary directory, the interpreter and the allowed system files
- **THEN** the guard refuses the path
