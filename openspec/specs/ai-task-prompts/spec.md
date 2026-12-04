# ai-task-prompts Specification

## Purpose
How the package loads a task prompt by name from its `ai/tasks/` folder, and the error that a name which is not a prompt of that folder raises.

## Requirements

### Requirement: A task prompt loads only from the tasks folder of the package
`load_task_prompt` SHALL return the text of the named file of `ai/tasks/` without the white space at its start and end. For a name that is not a file of that folder, also a name that resolves outside it, it SHALL raise `TaskPromptNotFoundError` whose message names the prompt, and SHALL NOT return an empty string.

#### Scenario: A prompt of the folder loads
- **WHEN** a caller loads `style_ste100.md`
- **THEN** it gets the text of the file, with content and without white space at its start and end

#### Scenario: A missing prompt raises
- **WHEN** a caller loads `missing.md`
- **THEN** `TaskPromptNotFoundError` is raised and its message names `missing.md`

#### Scenario: A name outside the folder raises
- **WHEN** a caller loads `../personas/devsecops/role.md`
- **THEN** `TaskPromptNotFoundError` is raised and its message names `role.md`

### Requirement: fill_prompt is removed
The source MUST NOT hold `fill_prompt` or `PROGRAMS_PLACEHOLDER`.

#### Scenario: Search the source
- **WHEN** A search runs `git grep -n 'fill_prompt\|PROGRAMS_PLACEHOLDER' src`.
- **THEN** The search gives no match.

### Requirement: No new template dependency
The change MUST NOT add a template dependency, and Jinja2 stays at version 3.1.6.

#### Scenario: Read the dependency list
- **WHEN** A test reads the project dependency list.
- **THEN** Jinja2 3.1.6 is present and no template library is added.

### Requirement: A prompt read with no context keeps its marker text
`load_task_prompt` MUST return the stripped file text without rendering it.

#### Scenario: The GitHub prompt keeps its markers
- **WHEN** a test loads `benchmark_embedding_eval_pairs.md`
- **THEN** the text holds `${{ github.workflow }}-${{ github.ref }}`
