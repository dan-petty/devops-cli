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

### Requirement: Review environment has no conventions reader
The module `devops_cli.ai.review.review_environment` SHALL NOT define `nearest_conventions`, its directory walk, or `_TARGET_CONVENTIONS_CANDIDATES`, while `reviewed_tree` and `validate_criteria_command` remain operational.

#### Scenario: Module names
- **WHEN** a test inspects `devops_cli.ai.review.review_environment`
- **THEN** `nearest_conventions` and `_TARGET_CONVENTIONS_CANDIDATES` are absent, and `reviewed_tree` and `validate_criteria_command` succeed

### Requirement: Task prompt makes no claim about conventions
The task file `src/devops_cli/ai/tasks/review.md` SHALL NOT tell the model to judge against target conventions files (`AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `README.md`) that the review does not provide.

#### Scenario: Prompt text
- **WHEN** a test reads `src/devops_cli/ai/tasks/review.md`
- **THEN** the text names no `AGENTS.md`, `CLAUDE.md`, or target conventions files

### Requirement: Documents match the code
`docs/SELF_IMPROVEMENT.md` SHALL NOT name `conventions_digest` or describe swapping conventions files between benchmark arms.

#### Scenario: Document text
- **WHEN** `docs/SELF_IMPROVEMENT.md` is checked
- **THEN** it holds neither `conventions_digest` nor a step that copies conventions between arms
