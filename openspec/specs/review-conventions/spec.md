# review-conventions Specification

## Purpose
Which project files a review copies with the code it reviews, and which file a generated AGENTS.md routes a review to: a defect corpus and a pull request checkout carry the source project's `AGENTS.md` and no review guards file.

## Requirements

### Requirement: A defect corpus carries no review guards file
`devops review corpus generate` SHALL copy no conventions file (`AGENTS.md` or peer files) and no `.devops/review.md` into the corpus, also when the source project keeps them.

#### Scenario: A source in a repository that keeps review guards
- **WHEN** `devops review corpus generate` runs on a source inside a repository that holds `AGENTS.md` and `.devops/review.md`
- **THEN** the corpus holds neither `AGENTS.md` nor `.devops/review.md`

### Requirement: A pull request checkout takes no review guards file from its base
The checkout of a pull request review SHALL write only the head version of each changed file and SHALL neither read nor write `AGENTS.md`, its peer files, or `.devops/review.md` from the base.

#### Scenario: A base that keeps review guards
- **WHEN** a pull request whose base holds `AGENTS.md` and `.devops/review.md` and whose head changes `src/a.py` is materialized
- **THEN** the checkout holds `src/a.py`, holds neither `AGENTS.md` nor `.devops/review.md`, and makes no request for `.devops/review.md` or `AGENTS.md`

### Requirement: A generated AGENTS.md routes no task to a review guards file
`devops ai agents` SHALL write an `AGENTS.md` that names no `.devops/review.md`, also in a project that keeps one.

#### Scenario: A project that keeps review guards
- **WHEN** the agent instructions are scaffolded in a project that holds `.devops/review.md`
- **THEN** the generated `AGENTS.md` does not name `.devops/review.md`

### Requirement: Documents match the code
`docs/SELF_IMPROVEMENT.md` SHALL NOT name `conventions_digest` or describe swapping conventions files between benchmark arms.

#### Scenario: Document text
- **WHEN** `docs/SELF_IMPROVEMENT.md` is checked
- **THEN** it holds neither `conventions_digest` nor a step that copies conventions between arms

### Requirement: The review environment finds the repository and checks a criterion command
`reviewed_tree` SHALL give the root of the repository that holds a folder. `validate_criteria_command` SHALL accept a command of the read-only allowlist.

#### Scenario: A subfolder and a read-only command
- **WHEN** a test calls `reviewed_tree` for a subfolder of a repository, and `validate_criteria_command` for `git status`
- **THEN** the first call gives the root of the repository, and the second call accepts the command with no error
