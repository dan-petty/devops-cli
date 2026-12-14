## ADDED Requirements

### Requirement: A child with a private TMPDIR gets a folder that the call removes

When `run_subprocess` gets `private_tmpdir=True`, the default process runner SHALL make a folder with the prefix `CONST_CHILD_TMPDIR_PREFIX` before it starts the child. It SHALL set `TMPDIR` of the child to that folder, on top of the caller `env`. The runner SHALL remove the folder when the call ends, also after an error. A call that the dry run only plans MUST NOT make a folder.

#### Scenario: The folder of a child goes away after a normal exit, a non-zero exit and a timeout

- **WHEN** a test installs `popen_answering` with an answer that makes a folder `kustomize-1` in the `TMPDIR` of the child
- **AND** the answer then exits 0, exits 3 or raises `TimeoutExpired`
- **AND** the test calls `run_subprocess(["kubectl", "kustomize", "app"], private_tmpdir=True)`
- **THEN** the child got a `TMPDIR` in the temporary folder of the test, with the prefix `CONST_CHILD_TMPDIR_PREFIX`
- **AND** the other keys of the caller `env` reach the child
- **AND** the folder does not exist after the call

#### Scenario: A dry run makes no folder

- **WHEN** a test turns dry-run mode on and calls `run_subprocess(["kubectl", "apply", "-k", "app"], private_tmpdir=True)`
- **THEN** the call returns a `PlannedProcessResult`
- **AND** the temporary folder of the test holds no entry with the prefix `CONST_CHILD_TMPDIR_PREFIX`

### Requirement: The stop of the recorded children removes the open private folders

`stop_children()` SHALL remove each private `TMPDIR` folder of a call that has not ended, after it stops the recorded children. It SHALL remove them also when it finds no live child. `SigtermExport` runs this stop on a thread and waits for it for the stop grace. So when every recorded child ends in that grace, a SIGTERM SHALL remove the open folders before the process ends.

#### Scenario: SIGTERM of a devops-cli process removes the folder of its child

- **WHEN** a test starts a fresh interpreter that calls `install_sigterm_export()`
- **AND** the interpreter calls `run_subprocess` with `private_tmpdir=True` for a `sh` child that writes its `TMPDIR` to a file and runs `sleep`
- **AND** the test sends SIGTERM to the interpreter once the file holds the path
- **THEN** the interpreter ends with `-SIGTERM`
- **AND** the folder was in the temporary folder of the test, and the folder does not exist

#### Scenario: A stop removes the folder of a call that has not ended

- **WHEN** a worker thread calls `run_subprocess` with `private_tmpdir=True` through `popen_answering`, with an answer that blocks until the test releases it
- **AND** the test calls `stop_children()` while the answer blocks
- **THEN** the folder does not exist when `stop_children()` returns
- **AND** the call of the worker ends after the release

### Requirement: The children that clone remote kustomize bases get a private TMPDIR

These children SHALL run with `private_tmpdir=True`: the `kubectl kustomize` build of `build_manifest_path` and `render_manifest_path`, and the children of `devops kustomize build`, `diff` and `apply`. The `kubectl apply -k` and `kubectl delete -k` calls of `deploy-stack` and `teardown-stack` SHALL run with it too. So SHALL each tool of the direct tool executor. The sandbox tool executor MUST NOT pass the option, so its tools keep the `TMPDIR` of the sandbox.

#### Scenario: A kustomize build runs with a private TMPDIR

- **WHEN** a test builds a kustomization folder through `build_manifest_path` with `process_fake`
- **THEN** the `kubectl kustomize` call has `private_tmpdir=True`

#### Scenario: The devops kustomize commands run with a private TMPDIR

- **WHEN** a test invokes `devops kustomize build`, `devops kustomize diff` and `devops kustomize apply` with `process_fake`
- **THEN** each child call has `private_tmpdir=True`

#### Scenario: The kustomization calls of the stack run with a private TMPDIR

- **WHEN** a test runs `deploy-stack` and `teardown-stack` with `process_fake`
- **THEN** each `kubectl apply -k` and `kubectl delete -k` call has `private_tmpdir=True`

#### Scenario: The direct executor gives each tool a private TMPDIR and the sandbox does not

- **WHEN** a test runs one tool through the direct tool executor and one through the sandbox tool executor with `process_fake`
- **THEN** the call of the direct executor has `private_tmpdir=True`
- **AND** the call of the sandbox executor has `private_tmpdir=False`
