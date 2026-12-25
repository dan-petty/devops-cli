## MODIFIED Requirements

### Requirement: One criterion in one part with one repair
The split planner (`src/devops_cli/roadmap/split/split.py`) with `src/devops_cli/ai/tasks/roadmap_split.md` SHALL allow 1 repair call when deterministic checks fail, assign every parent criterion to exactly one of 2 to 5 acyclic parts, and keep each part's task groups at most 5 `changes` paths. A part whose title or body intake refuses, or whose title gives no `type/*` label, SHALL fail the checks before the first create.

#### Scenario: Exact criterion coverage and repair
- **WHEN** Split runs on a fixture of item #4566 with 3 criteria, or a first reply fails deterministic checks followed by a valid or invalid repair
- **THEN** Valid output assigns each criterion once across 3 acyclic parts; a failed repair files no part

#### Scenario: A title that intake refuses
- **WHEN** part 2 of the first reply has a title summary of 61 characters
- **THEN** the model gets the one repair call, and no part is filed before the repair

#### Scenario: A title with no known type
- **WHEN** part 2 of the first reply has the title `Split the parser`, and the repaired reply gives it the type `fix`
- **THEN** no part is filed before the repair, and part 2 holds `type/bug`
