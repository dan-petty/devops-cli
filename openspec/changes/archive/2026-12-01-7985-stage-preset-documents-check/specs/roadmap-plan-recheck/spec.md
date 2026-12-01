## MODIFIED Requirements

### Requirement: The rewrite adds a Verification line
The rewrite SHALL add one `Verification:` line under the first task of each group that has none. The command SHALL be `uv run devops ci test` with the test files of the `Changes:` line, or the documents check of the toolchain preset of the repository when the group changes only documents. A behavior group SHALL get the `fails on the base` form. The rewrite SHALL NOT write a command that `read_verification` refuses.

#### Scenario: A group with a test file
- **WHEN** a group has no `Verification:` line and its `Changes:` line names `tests/test_sample.py`
- **THEN** the rewritten group has the line `Verification:` with the command `uv run devops ci test tests/test_sample.py`, and `read_verification` accepts the command.

#### Scenario: A document group of a neutral repository
- **WHEN** a group changes only documents, has no `Verification:` line, and the preset of the repository is `neutral`
- **THEN** the rewrite adds no line to the group

## ADDED Requirements

### Requirement: A run with a base refuses an undeclared documents check
A run with a base SHALL refuse, with the gate `docs-check`, each verification command of `tasks.md` that is the documents check of a toolchain preset which the preset of the repository does not declare. A message that another gate gave already SHALL be no second refusal. A run with no base SHALL judge only the `verify` command of a group, with the form gate.

#### Scenario: A documents task of a neutral repository
- **WHEN** a branch of a `neutral` repository holds a plan whose documents task has the `Verification:` line `uv run devops ci docs`, and the run has a base
- **THEN** the folder is refused with the gate `docs-check`

#### Scenario: A documents task of a devops-cli repository
- **WHEN** the same plan is on a branch of a `devops-cli` repository
- **THEN** the run refuses nothing for the documents task
