# command-checkout-root Specification

## Purpose

Which folder `devops uv`, `devops test run` and the scans that name a file use as their root, in a workspace, in a clone below it and in a linked worktree.

## Requirements

### Requirement: The uv and test commands start in the checkout they run in
`devops uv sync`, `lock`, `run` and `python-install`, and `devops test run`, SHALL start their process in the nearest folder, from the working directory upward, that holds `.git` or `pyproject.toml`. `devops uv python-install` SHALL read the `.python-version` of that folder when the caller gives no version.

#### Scenario: A clone and a linked worktree of the clone
- **WHEN** each command runs in a clone under `repos/` of a workspace that holds a `pyproject.toml`, and then in a linked worktree of the clone
- **THEN** each process starts in the clone, and then in the worktree, and the version is the one of that folder

#### Scenario: A workspace folder without git
- **WHEN** each command runs in a workspace folder that holds a `pyproject.toml` and no `.git`
- **THEN** each process starts in the workspace folder

### Requirement: A scan names a file by its path in the checkout that holds the target
The location of a finding of `devops scan complexity`, Kube-linter, Kubeconform and Pluto SHALL hold the path of the file from the nearest folder, from the target of the scan upward, that holds `.git` or `pyproject.toml`.

#### Scenario: A file of a clone
- **WHEN** a scan of a clone under `repos/` of a workspace finds a problem in its `src/devops_cli/core/thing.py` or `k8s/app.yaml`
- **THEN** the location starts with that path, and not with the path of the clone in the workspace

#### Scenario: A scan of the workspace folder
- **WHEN** Kube-linter, Kubeconform or Pluto scans the workspace folder, and the workspace and its clone `repos/org/app` each hold `k8s/app.yaml`
- **THEN** the locations start with `k8s/app.yaml` and with `repos/org/app/k8s/app.yaml`
