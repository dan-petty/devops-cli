## ADDED Requirements

### Requirement: The job proves an undeclared documents check on the base before the first step
Before the first step of a run, the job SHALL run on the base commit each verification command of an open group that is the documents check of a toolchain preset, where the preset of the repository does not declare it. The checkout SHALL return to its branch with a clean tree. A step SHALL run a command that passed again.

#### Scenario: A check that passes and then fails on the change
- **WHEN** the command exits 0 on the base, exits 1 at the exit of a step, and exits 0 after a repair turn
- **THEN** the step gets its repair turn, and the run ends at the draft

#### Scenario: A check that the preset declares
- **WHEN** a repository with the `devops-cli` preset has a plan that names `uv run devops ci docs`
- **THEN** the job runs the command in its step only

#### Scenario: A branch that holds work
- **WHEN** the branch of a `neutral` repository holds the commit of group 1, and open group 2 names the command
- **THEN** the job runs the command on a checkout without that commit, and the step of group 2 runs on a checkout with it

### Requirement: A check that fails on the base stops the item before a model request
When such a command exits 1 on the base, the job SHALL stop the item with the class `plan_defect`, name the command and its output in the stop comment, make no model request and push nothing. Any other failed end SHALL keep the class that its status and its text give.

#### Scenario: A check that fails on the base
- **WHEN** a repository with the `neutral` preset has a plan that names `uv run devops ci docs`, and the command exits 1 on the base
- **THEN** the item stops with `plan_defect`, the model gets no request, the branch on `origin` gains no commit, and the comment names the command and its output

#### Scenario: A check that a signal ends
- **WHEN** the same command exits 137 on the base
- **THEN** the item stops with the class `oom`, and the model gets no request
