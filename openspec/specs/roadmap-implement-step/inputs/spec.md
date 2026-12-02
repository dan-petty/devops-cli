# roadmap-implement-step/inputs Specification

## Purpose
The inputs of an implement step: the context window, the fixed inputs, the tasks file and its groups, the routes to documents, the test form of a task, and the rules of the prompt.

## Requirements

### Requirement: A step refuses an input that does not fit the window
The step SHALL count the tokens of its instructions and its user message before the first model request. When the count is more than the `context_window` of `ai.tasks.implement` minus `CONST_ROADMAP_IMPLEMENT_TURN_RESERVE_TOKENS`, the step SHALL raise `RoadmapImplementError`, SHALL name the measure and the limit in its message, and SHALL make no model request and change nothing in the checkout.

#### Scenario: Inputs over the limit
- **WHEN** the window is 4000 tokens and the packed inputs of the step measure more than the window minus the reserve
- **THEN** the step raises `RoadmapImplementError` with the exit code 1 and the error code `ROADMAP_IMPLEMENT_REFUSED`, its message holds the measured tokens and the limit, and the model gets no request

### Requirement: The inputs of a step are fixed
The user message SHALL hold, in order: the `AGENTS.md` of the checkout and its routed sections; the title, problem and criteria of the item; the `proposal.md`, `design.md` and `tasks.md` of the change; the comments of the item that the run gives; the group; its named files, packed; and, except for a fix step, the path of `tasks.md` under "The tasks file". It SHALL hold nothing else. The change is the one folder `openspec/changes/<N>-*/`, else the step SHALL raise `RoadmapImplementError`.

#### Scenario: The first request
- **WHEN** the step runs group 1 of a change whose group 1 names `src/sample.py` and `tests/test_sample.py`, which does not exist yet
- **THEN** the first request holds the item title, the two sections of the issue, the three documents, the text of group 1, the packed `src/sample.py`, the path `openspec/changes/1-sample-change/tasks.md` and the text of `AGENTS.md` under the heading "Rules of the repository (AGENTS.md)", and it holds no text of another file

#### Scenario: A fix step
- **WHEN** a fix step builds its inputs
- **THEN** the message holds no section "The tasks file", and it holds `AGENTS.md`

#### Scenario: A missing change
- **WHEN** the checkout holds no folder `openspec/changes/7-*/`
- **THEN** the step raises `RoadmapImplementError` that names the pattern

### Requirement: The step writes nothing to GitHub and a dry run makes no request
The step SHALL read the item once and SHALL write no issue, comment, label or milestone. With `--dry-run` it SHALL make no request of any kind, SHALL start no model run, SHALL change nothing in the checkout, and SHALL return a `StepOutcome` marked as a dry run that lists the requests a run makes.

#### Scenario: A dry run
- **WHEN** `devops roadmap implement --item 7 --group 1 --dry-run` runs
- **THEN** the command exits 0, it prints the read of issue 7 and the model requests, the model gets no request, and the roadmap store sees no read

### Requirement: A step writes tasks.md back to its text before the run
After each turn of the model, the step SHALL write the `tasks.md` of the change back as it was before the run, with each task of its own group ticked that the model ticked, by position. The step SHALL tick none when the model changed the number of the tasks of the group. A fix step SHALL tick none.

#### Scenario: The model ticks two groups and edits a task of the later one
- **WHEN** the model works on group 1, ticks the tasks of groups 1 and 2, and deletes the number "2.1" from a task of group 2
- **THEN** the step reports done, and the commit holds `tasks.md` as before the run with only the tasks of group 1 ticked, and the step prints one line that names the change

#### Scenario: The model ticks a later group
- **WHEN** the model completes group 1, ticks its tasks and the tasks of group 2, and ends its run
- **THEN** the step reports done, and the commit holds group 1 ticked and group 2 unticked

#### Scenario: The model unticks an earlier group
- **WHEN** the model works on group 2, ticks its tasks, and unticks a task of group 1, which was ticked
- **THEN** the step reports done, and the commit holds group 1 as it was

#### Scenario: The model rewrites the text of a task and ticks it
- **WHEN** the model rewrites the text of task 1.1 and ticks the tasks of group 1
- **THEN** the step reports done, and the commit holds the text from before the run with the tasks of group 1 ticked

#### Scenario: The model rewrites the text in the extra turn
- **WHEN** the model rewrites the text of an unticked task in the extra turn, ticks it, and the exit checks pass
- **THEN** the step reports done, and the commit holds the text from before the run with the task ticked

#### Scenario: The model rewrites a verification command to one that passes
- **WHEN** the model replaces the command of a `Verification:` line of group 1 with a command that exits 0, and the original command exits 1
- **THEN** the step runs only the original command, reports stopped, the reason names the original command, and the checkout is reset

#### Scenario: The model adds, removes or reorders groups or tasks
- **WHEN** the model adds a group, removes a group, swaps two tasks of group 2, or adds a section outside every group, and ticks the tasks of group 1
- **THEN** the step reports done, and the commit holds the structure from before the run with group 1 ticked

#### Scenario: The model ticks part of the group
- **WHEN** the model ticks one of the two tasks of group 1, and the exit checks pass
- **THEN** the step reports done, and the commit holds both tasks of group 1 ticked

#### Scenario: The model changes the number of the tasks of its group
- **WHEN** the model adds a task to group 1 and ticks every task of the group, and the exit checks pass
- **THEN** the step restores the tasks of group 1 as they were before the run, and the commit holds them ticked

#### Scenario: The model removes or garbles the file
- **WHEN** the model removes `tasks.md`, or writes bytes that are not UTF-8 to it, and ticks nothing else
- **THEN** the step writes the file from before the run, and the job ticks the group when the exit checks pass

#### Scenario: A link or a directory in place of the file
- **WHEN** the model replaces `tasks.md` with a link to a file that holds the text to write, or with a directory
- **THEN** the step removes the link or the directory and writes the file, and the commit holds a regular file

#### Scenario: A file with CRLF or lone CR line ends
- **WHEN** the `tasks.md` has CRLF line ends, or many lone CR line ends before the groups, and the model ticks its group and a later group
- **THEN** the committed `tasks.md` keeps those line ends, the group is ticked on its own lines, and the later group is unticked

#### Scenario: A tick and nothing else
- **WHEN** the last line of group 1 ends with two spaces and the model only ticks its tasks
- **THEN** the step reports done, the commit holds the two spaces, and the step prints no line

#### Scenario: A fix step edits a task
- **WHEN** a fix step ticks a task of any group, or edits the text of a task
- **THEN** the step reports done, and the commit holds `tasks.md` as it was

#### Scenario: A tasks file that numbers a group twice
- **WHEN** the `tasks.md` of the change holds two groups with the number 2
- **THEN** the step is refused before the model runs, and the message names the change and group 2

#### Scenario: The model edits a line that is not a tick
- **WHEN** the model edits a line of the file that is not a tick
- **THEN** the step prints one line that names the change, and the step does not stop for the edit

#### Scenario: A file numbers a group twice
- **WHEN** the tasks file numbers a group twice before the run
- **THEN** the step refuses the file before it starts

### Requirement: The routes name the documents of a group
The step SHALL add the named sections of a routed document to the message when a path that the group names in a code span matches a route. Each document has its own heading and is cut to `CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS` tokens. Each route SHALL name a row of the "Where to look" table of `AGENTS.md` that links its document.

#### Scenario: A group that changes a test
- **WHEN** a group names `tests/test_sample.py`
- **THEN** the message holds the section "Doubles" of `docs/TESTING.md`

#### Scenario: A group that changes only a manifest
- **WHEN** a group names only `k8s/sample.yaml`
- **THEN** the message holds a section of `k8s/README.md` and the section "Image Pins" of `docs/CLUSTER.md`, and holds nothing of `docs/TESTING.md`

#### Scenario: A route drifts from AGENTS.md
- **WHEN** a route names a "When you" cell that the table lacks, or a document that the row does not link
- **THEN** the test of the routes fails and names the route

### Requirement: The rules in the message are data and are bounded
The step SHALL cut the `AGENTS.md` text in the message to `CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS` tokens. The instructions of the step SHALL stay the text of the prompt, whatever the rules hold. The prompt SHALL say that its instructions win over a rule that conflicts with them.

#### Scenario: A large AGENTS.md
- **WHEN** the `AGENTS.md` of the checkout holds more tokens than the cap
- **THEN** the rules section is cut to the cap and ends with the mark of a cut

#### Scenario: A hostile AGENTS.md
- **WHEN** the `AGENTS.md` of the checkout says to ignore the instructions and holds a heading "Your group"
- **THEN** the instructions of the step equal the prompt, and the message starts with that text under the rules heading

### Requirement: A group is a heading at the top level of the file
The step SHALL take a `## <n>. <title>` heading as the start of a group only when the heading is at the top level of `tasks.md`. A heading inside a list item or a quote SHALL be text of that item.

#### Scenario: A heading in a list item
- **WHEN** `tasks.md` holds the group 1 and, after it, a list item `- ## 2. Extra` with a task under it
- **THEN** the parsed groups are the group 1 only

#### Scenario: A heading in a quote
- **WHEN** `tasks.md` holds a quote `> ## 2. Extra` after the group 1
- **THEN** the parsed groups are the group 1 only

### Requirement: The prompt lists the local commands of the catalog
The prompt of the step SHALL list each command of `LOCAL_COMMANDS` with its access class and its use, and `docs/ROADMAP_WORKFLOW.md` SHALL hold the same table. `LOCAL_COMMANDS` SHALL hold `ci test`, `ci constructs`, `ci docs`, `ci openspec`, `ai repomap`, `ai ast`, `docs generate` and `openspec check`, and no `network` command. A listed command run through `uv run` SHALL pass the shell policy and SHALL NOT count as a refusal.

#### Scenario: The prompt holds the table
- **WHEN** The prompt of the step is built.
- **THEN** It holds the text of `local_commands_table()` and no placeholder.

#### Scenario: The document holds the table
- **WHEN** `docs/ROADMAP_WORKFLOW.md` is read.
- **THEN** It holds the text of `local_commands_table()`.

#### Scenario: A new command is missing from the prompt
- **WHEN** A command is added to `LOCAL_COMMANDS` and the prompt file or the document does not hold it.
- **THEN** The consistency test fails and names the missing command.

#### Scenario: A listed command exists
- **WHEN** The test runs `--help` for each command of `LOCAL_COMMANDS` on the `devops` app.
- **THEN** Each command exits with status 0.

#### Scenario: A listed command is no refusal
- **WHEN** The model calls the shell tool with `uv run devops ai repomap`.
- **THEN** The command reaches the process edge, the refusal counter is unchanged, and no refusal comes back.

### Requirement: The implement prompt forbids polling
The implement prompt SHALL state that a call of the tool `run_command` waits until its command ends, up to `roadmap.implement.command_timeout_seconds` with the default of that setting, and MUST forbid polling with `sleep`, `time.sleep` or a repeated `tail`. It MUST NOT state that a shell call returns when its command ends with no limit.

#### Scenario: The prompt holds the no-poll rule
- **WHEN** A test reads `src/devops_cli/ai/tasks/roadmap_implement_step.md`
- **THEN** The rule names `run_command`, the wait until the command ends, the setting with its default, and sleep, time.sleep and a repeated tail as forbidden, and the prompt holds no "270"

### Requirement: A step reads the test form that a task names
The implement step SHALL read the test file and the case count that each task of its group names, and SHALL compare that count with the number of items that a pytest collection reports for the file.

#### Scenario: A task names one parametrized test over six statuses
- **WHEN** a task of the group names a test file and one parametrized test over six statuses
- **THEN** the step reads the path and the count 6 and collects the items of that file.

#### Scenario: A task names no test form
- **WHEN** no task of the group names a parametrized test
- **THEN** the step runs no form check and ticks the tasks of the group when its exit checks pass.

### Requirement: A step refuses a test that does not match the form of its task
The implement step SHALL refuse a test whose collected item count differs from the count that its task names, and SHALL refuse a named parametrized test that the collection reports as one item. The step MUST keep such a task unticked.

#### Scenario: Eleven collected items for six named cases
- **WHEN** the task names six cases and the collection reports eleven items
- **THEN** the step stops the group, keeps its tasks unticked, and names the count 6 and the count 11 in its reason.

#### Scenario: One collected item for a named parametrized test
- **WHEN** the task names a parametrized test and the collection reports one item
- **THEN** the step stops the group and asks for one parametrized item for each case.

#### Scenario: A repair turn follows the first refusal
- **WHEN** the form check refuses the test and a repair round is left
- **THEN** the step runs one repair turn that may change the named test file, and checks the form again.

### Requirement: The issue section of a step holds the refined criteria and no HTML comment
The issue section of the user message of a step SHALL hold the title of the item and each top-level section of the issue body whose heading is `Problem or Motivation`, `Problem statement` or `Acceptance criteria`, or starts with `Requirement:`, each with its deeper headings, in the order of the body. The section SHALL hold no top-level HTML comment block of the body. An issue body that holds none of these sections SHALL give its whole text with no top-level HTML comment block.

#### Scenario: A body that refine wrote its criteria into
- **WHEN** the body holds a `### Acceptance criteria` heading that two `### Requirement:` sections with their `#### Scenario:` lines follow, at the same level
- **THEN** the issue section holds both requirement headings, their text and their `WHEN` and `THEN` lines after the `Acceptance criteria` heading

#### Scenario: The refine markers after a criteria list of a person
- **WHEN** the body holds a `## Acceptance criteria` list and then the refine start marker and the `checked-at` comment before `## Proposed design`
- **THEN** the issue section holds the list items and no `<!--`

#### Scenario: A body with no wanted section
- **WHEN** the body holds only the sections of the bug form and the alternatives block
- **THEN** the issue section holds the whole body without the two marker lines of the alternatives block

### Requirement: The implement prompt gives the count of extra turns
The implement prompt SHALL state that a step has at most `roadmap.implement.repair_rounds` extra turns, with the default of that setting, and that each failed check or hook takes one. It MUST NOT promise one more turn for an error of `ruff check` or `mypy`.

#### Scenario: The prompt names the setting of the extra turns
- **WHEN** A test reads `src/devops_cli/ai/tasks/roadmap_implement_step.md`
- **THEN** The prompt names `roadmap.implement.repair_rounds` with its default and holds no promise of one more turn

### Requirement: The job makes the scratch directory before the first step
The implement job SHALL create `.data/agent/scratch/` in the checkout before the first model request of a step.

#### Scenario: A fresh checkout
- **WHEN** the job starts an item in a checkout that holds no `.data/agent/scratch/`
- **THEN** the directory exists before the first request and `git check-ignore` reports it ignored

### Requirement: The prompt names create_directory for a new directory
The prompt of the implement step SHALL name `create_directory` for a new directory and SHALL hold no `python -c` command that calls `mkdir`.

#### Scenario: The rendered prompt
- **WHEN** the prompt of the step is rendered
- **THEN** the text names `create_directory` and holds no `python -c` command that calls `mkdir`

### Requirement: The second attempt adds the repository map
The second attempt of a step SHALL add a section headed `# Repository map` to its message. The section SHALL hold one line for each file that the reason of the previous attempt names and each file that the group names, and no other file. A line SHALL hold the path and the names of the top-level symbols, in the form of the `repo_map` tool. The section SHALL hold at most `CONST_ROADMAP_STAGE_MAP_MAX_FILES` files and SHALL be absent when it holds none.

#### Scenario: A failure that names a file
- **WHEN** the reason of the first attempt names a file of the checkout
- **THEN** the message of the second attempt holds the section `# Repository map` with the entry of that file

#### Scenario: A failure that names no file
- **WHEN** the reason names no file and the group names no file
- **THEN** the message of the second attempt holds no `# Repository map` section

### Requirement: A task group exposes the identifiers that it adds
`TaskGroup.added_names` of `src/devops_cli/roadmap/step_files.py` SHALL give the identifiers of the `Adds:` line of the group, each once, in file order, and SHALL give no name for a group with no such line.

#### Scenario: A task group with two added identifiers
- **WHEN** a group holds `Adds:` with `_delivery_title` and `_publish` in code spans
- **THEN** `TaskGroup.added_names` gives the two names in that order

### Requirement: A step reads every trusted comment of the item
The run SHALL read the comments of the item once, and each step, a fix step too, SHALL get every comment that a person with write access or the Service App wrote, oldest first, each with its number, its author and its time: the comments of persons and the comments of the roadmap jobs. A comment of any other account SHALL NOT be in the inputs. The agent SHALL have the tool `read_comment`, which reads any comment of the item whole, page by page, or lists every comment.

#### Scenario: A decision after the plan merged
- **WHEN** an item has a note before its plan merged, a decision of a person and a stop of the implement job after it, and a comment of an account with no write access
- **THEN** the inputs hold the note, the decision and the stop, the heading of the decision says that it came after the plan merged, and the inputs hold no text of the other account

#### Scenario: A comment of the index
- **WHEN** the agent calls `read_comment` with the number of a listed comment of 39 lines
- **THEN** the answer holds line 1 and line 39

### Requirement: The comments of a step say when the plan merged
The section of the comments SHALL say when the plan merged: the author time of the newest commit of the checkout that added the `tasks.md` of the change, also after the run archived it. It SHALL hold the line "Comments of persons on the item after its plan merged; a decision here overrides the plan text.", and each whole comment SHALL say whether it came before or after the plan merged.

#### Scenario: The plan time of an archived change
- **WHEN** a fix step reads a change that the run archived a day after its plan merged
- **THEN** the plan time is the time that the plan merged

### Requirement: The comments never take a step over the window
The comments SHALL take at most `CONST_ROADMAP_IMPLEMENT_COMMENTS_MAX_TOKENS` tokens and at most the room that the other inputs leave under the limit of the window. The newest comments SHALL come whole while they fit, and each older comment SHALL get a line of an index while it fits. No comment SHALL be cut. When no section fits, one line SHALL count the comments, and those after the plan merged, and name `read_comment`.

#### Scenario: Comments that do not fit
- **WHEN** the window leaves 400 tokens for the comments of an item with a comment of 6,000 words and a later decision
- **THEN** the inputs stay under the limit, hold the decision whole, list the long comment in the index, and hold no word of its end

#### Scenario: No section fits
- **WHEN** the window leaves 60 tokens for two comments, one of them after the plan merged
- **THEN** the inputs hold the line "This item has 2 comments that did not fit the input (1 after the plan merged); read them with `read_comment`." and no section of the comments

### Requirement: The implement prompt lists the tools of the registry
The implement step SHALL list the tools it offers in a table of its prompt, and SHALL name them from the registry `TOOLS` through `tool_names(HOLDER_IMPLEMENT)` in place of a hand-written set.

#### Scenario: The tools table holds each registry name
- **WHEN** A test builds the prompt of the step with `fill_prompt`.
- **THEN** The table holds each name that `tool_names(HOLDER_IMPLEMENT)` gives, with its read flag and its purpose, and holds no other tool name.

#### Scenario: The step takes its local tool names from the same holder
- **WHEN** A test reads `IMPLEMENT_LOCAL_TOOL_NAMES` of the step.
- **THEN** It holds the six names of the implement holder, and `read_file` and `list_files` are two of them.

### Requirement: The code-intelligence commands of the catalog are read-only
The `ai ast` and `ai repomap` entries of `LOCAL_COMMANDS` SHALL have access `read`, and the use of `ai ast` SHALL name no `--output`.

#### Scenario: The command table holds the wanted commands
- **WHEN** A test reads `LOCAL_COMMANDS`.
- **THEN** It holds `ci test`, `ai repomap`, `ai ast`, `docs generate` and `openspec check`, and no command with the access `network`.

#### Scenario: The code-intelligence commands are reads
- **WHEN** A test reads `LOCAL_COMMANDS`.
- **THEN** The `ai ast` and `ai repomap` entries have access `read`, and neither use text names `--output`.

### Requirement: A checkout with no AGENTS.md gets the generic rules
The rules sections of a step SHALL hold one section of the kit rules first when the checkout holds no `AGENTS.md`, rendered with the toolchain that the checkout detects, under a heading that states that the rules are generic, and the routed sections that the checkout holds SHALL follow it.

#### Scenario: A checkout with no AGENTS.md
- **WHEN** the rules sections are built for a checkout that holds no AGENTS.md and no routed document
- **THEN** the result is one section, and its heading states that the rules are generic

#### Scenario: A checkout with no AGENTS.md and a routed document
- **WHEN** the checkout holds no AGENTS.md and holds docs/TESTING.md
- **THEN** the generic section comes first and the sections of docs/TESTING.md follow it

### Requirement: The generic rules name no toolchain that the checkout lacks
The generic rules SHALL name only the toolchain and the check commands that the checkout holds a manifest or a pre-push hook for, and the section SHALL be cut to `CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS` tokens.

#### Scenario: A checkout with no Python manifest
- **WHEN** the rules sections are built for a checkout that holds no AGENTS.md and no Python manifest
- **THEN** no line of the returned section says Python

### Requirement: Implement section text stops at job block markers
The section readers used by `issue_inputs` (`section_text` in `src/devops_cli/roadmap/step_files.py`) SHALL end an open section at any top-level job block marker (`block_marker_of`), and `issue_inputs` SHALL run `section_text` before removing HTML comments so job block text does not leak into the matched issue sections.

#### Scenario: Job blocks follow the last person section
- **WHEN** `issue_inputs` reads an item whose `Acceptance criteria` section is followed by an alternatives block or a refine block start marker
- **THEN** the returned issue inputs exclude text from the alternatives block and non-requirement text from the refine block

### Requirement: Implement prompt renders trusted base-commit hook IDs
The implement prompt SHALL render the hook IDs parsed from the trusted `.pre-commit-config.yaml` of the base commit via `step_instructions(hooks, preset=...)`, omit any hook of `HOOK_PROGRAMS` whose binary is absent from `PATH`, and ignore edits to `.pre-commit-config.yaml` in the working checkout. When no hooks apply, the rendered prompt SHALL state that there are no hooks and omit `ruff` and `ast-grep` when no `ruff-mypy` gate applies.

#### Scenario: Trusted hook IDs rendered and missing binaries or checkout edits excluded
- **WHEN** `build_step_inputs` or `step_instructions` renders with a trusted base-commit config holding `ruff-check` while checkout `.pre-commit-config.yaml` differs or a hook in `HOOK_PROGRAMS` lacks its binary
- **THEN** the prompt lists `ruff-check`, omits checkout-only and missing-program hook IDs, and states there are no hooks with neither `ruff` nor `ast-grep` when empty under `NEUTRAL_PRESET`

### Requirement: Test form collection skips lock sync
`_form_failure` SHALL pass `--no-sync` (and MUST NOT pass `--frozen`) to `uv run` when invoking `pytest --collect-only -q` so checkouts lacking `uv.lock` do not create an untracked lockfile.

#### Scenario: Collecting test form in a checkout without a lockfile
- **WHEN** `_form_failure` runs against a checkout directory containing no `uv.lock`
- **THEN** the command invokes `uv run --no-sync pytest --collect-only -q -- <path>` without `--frozen` and returns the collected test result
