## MODIFIED Requirements

### Requirement: A verify command has the project form
`check_proposal` SHALL refuse a group whose `verify` command does not start with `uv run devops` as a whole word, unless it is a negative search. It SHALL refuse a `verify` command of the project form that the reader of verification commands refuses, and the problem SHALL hold the reason of the reader. The reason SHALL come from the table that the plan reader reads, so that the gate and the reader cannot differ.

#### Scenario: A pytest verify command is refused
- **WHEN** a group gives the `verify` command `uv run pytest tests/roadmap/test_stage.py`
- **THEN** `check_proposal` returns a problem that names the command and the accepted forms

#### Scenario: A devops command or a negative search is accepted
- **WHEN** a group gives the `verify` command `uv run devops ci test tests/roadmap/test_stage.py` or `! git grep -n old_name src/ tests/`
- **THEN** `check_proposal` returns no problem about the `verify` command

#### Scenario: A negative search that the step refuses
- **WHEN** a group gives the `verify` command `! git grep -n name src/ | cat` or `! git grep -O name src/`
- **THEN** `check_proposal` returns a problem that names the command and the reason that the reader gives

#### Scenario: A verify command that the step runs
- **WHEN** a group gives any of the commands `uv run devops ci`, `uv run devops docs check`, `! git grep -n absent_name src/ tests/` and `! git grep -nI -F old_name -- src/ tests/`
- **THEN** `check_proposal` returns no problem

### Requirement: A plan of a manifest names the tests that reference it
The stage job SHALL refuse a plan that changes a YAML manifest under `k8s/` and lists no test file that references that manifest, so that the plan covers each test of the manifest.

#### Scenario: The plan omits the test of the manifest
- **WHEN** the plan changes `k8s/devops/networkpolicy.yaml`, the job records `tests/commands/k8s/test_sample.py` as a reference to it, and the plan lists no such test
- **THEN** the problem names `k8s/devops/networkpolicy.yaml` and `tests/commands/k8s/test_sample.py`, and it asks for the test in `Changes:`

#### Scenario: The plan names the test of the manifest
- **WHEN** the plan changes `k8s/devops/networkpolicy.yaml` and lists `tests/commands/k8s/test_sample.py`
- **THEN** the path gate reports no problem that names either path

#### Scenario: The test builds the manifest path from its parts
- **WHEN** a test file holds the literals `devops` and `networkpolicy.yaml` in separate strings
- **THEN** the record names that test as a reference to `k8s/devops/networkpolicy.yaml`

#### Scenario: The test holds only the folder name
- **WHEN** a test file holds `devops` but not `networkpolicy.yaml`
- **THEN** the record names no reference to `k8s/devops/networkpolicy.yaml` for that file

#### Scenario: The job records no reference
- **WHEN** the gate gets no record, as a replay of a case with none does
- **THEN** the check reports no missing reference
