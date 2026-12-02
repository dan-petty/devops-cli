## ADDED Requirements

### Requirement: Every stage change trigger path exists
Each path of the stage change trigger set MUST name a file that the repository holds, so a moved module fails a check and cannot leave the set stale.

#### Scenario: Every trigger path holds a file
- **WHEN** a test reads each path of `STAGE_CHANGE_TRIGGER_PATHS` under `REPO_ROOT` of the checkout
- **THEN** the test asserts that a file sits at each path of the set

## MODIFIED Requirements

### Requirement: A stage change states its eval evidence
A pull request that changes `src/devops_cli/ai/tasks/roadmap_stage_change.md`, `src/devops_cli/roadmap/stage/stage_change.py`, `src/devops_cli/roadmap/stage/stage_form.py`, `src/devops_cli/roadmap/stage/stage_paths.py`, `src/devops_cli/roadmap/stage/stage_criteria.py`, `src/devops_cli/roadmap/stage/stage_eval_gates.py` or `src/devops_cli/roadmap/stage/stage_move.py` SHALL state the stage eval evidence in its body, and the readiness verdict SHALL block the merge when it does not.

#### Scenario: A stage change with no evidence is not ready
- **WHEN** a pull request changes `src/devops_cli/roadmap/stage/stage_change.py` and its body holds no stage eval evidence
- **THEN** the verdict holds one blocker of the kind `stage_eval` that names the path and the command

#### Scenario: A change of only the stage paths module asks for the evidence
- **WHEN** a pull request changes only `src/devops_cli/roadmap/stage/stage_paths.py` and its body holds no stage eval evidence
- **THEN** the verdict holds one blocker of the kind `stage_eval` that names the path

#### Scenario: A replay with two numbers is ready
- **WHEN** a pull request changes `src/devops_cli/roadmap/stage/stage_eval_gates.py` and its body holds `uv run devops roadmap eval stage --replay` with a number before and after
- **THEN** the verdict holds no blocker

#### Scenario: A live run with one model and two scores is ready
- **WHEN** a pull request changes `src/devops_cli/roadmap/stage/stage_move.py` and its body holds `uv run devops roadmap eval stage --model <name>` and a score before and after
- **THEN** the verdict holds no blocker
