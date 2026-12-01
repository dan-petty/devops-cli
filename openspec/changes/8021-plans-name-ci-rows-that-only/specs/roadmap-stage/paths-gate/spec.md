## ADDED Requirements

### Requirement: A verify command names a devops ci row that the checkout can run
`path_problems` SHALL refuse a `verify` command that names a whole-row gate check whose gate module file the target checkout does not hold, and the problem SHALL name the row and the missing file.

#### Scenario: plan of another repository names the k8s row
- **WHEN** a test calls `path_problems` with a group whose `verify` is `uv run devops ci --check --only k8s`, on a `StagedTree` that holds no `tests/gate/k8s.py`
- **THEN** the result holds one problem whose text holds `k8s` and `tests/gate/k8s.py`

#### Scenario: plan of devops-cli names the k8s row
- **WHEN** a test calls `path_problems` with the same group, on a `StagedTree` that holds `tests/gate/k8s.py`
- **THEN** the result holds no problem for that group
