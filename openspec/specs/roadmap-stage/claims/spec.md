# roadmap-stage/claims Specification

## Purpose
The claims of a plan that the stage job checks against the staged tree: constants, commands, options, MCP keys, model attributes, registry and ratchet places, and the programs of the Job and of a verify command.

## Requirements

### Requirement: The plan lists the registry and ratchet places that its changes need
The stage job SHALL build the registry and ratchet table from the module-level `REGISTRY_COUNTS` declarations of the test modules, and MUST NOT read a hand-copied table. The plan context SHALL list each matching entry with its `path:line`, and `check_proposal` MUST refuse a plan that adds a counted item and has no task whose text names the declared path.

#### Scenario: A new declaration appears in the table
- **WHEN** A test module adds a `REGISTRY_COUNTS` entry for a counted prefix, enum or table name.
- **THEN** The table builder returns that entry with its test path and line, and no hand-written table changes.

#### Scenario: New roadmap limit without a ratchet task
- **WHEN** A plan adds `DEFAULT_ROADMAP_EXAMPLE_LIMIT` and has no task for `tests/roadmap/test_roadmap_limit_classes.py`.
- **THEN** The context names `tests/roadmap/test_roadmap_limit_classes.py` and `check_proposal` returns a missing-path problem for it.

#### Scenario: New job write without one registry task
- **WHEN** A plan adds a write method and has no task for `tests/support/fakes/roadmap_store.py`.
- **THEN** The context names `tests/roadmap/test_roadmap_dry_runs.py`, the `WRITES` table in `tests/support/fakes/roadmap_store.py`, `tests/roadmap/test_roadmap_store_contract.py` and `src/devops_cli/roadmap/request_plan.py`, and `check_proposal` returns a problem for the fault-test path.

#### Scenario: A plan that names every listed place passes
- **WHEN** A plan adds a counted item and holds a task whose text names each declared path.
- **THEN** `check_proposal` returns no registry problem for that plan.

### Requirement: A plan number beside a constant matches the staged value
The plan check SHALL refuse a plan when a sentence names one known module-level integer constant of the staged tree, holds one candidate decimal number, gives that number to the constant, and that number differs from the value of the constant. A sentence gives a number to a constant when the number follows the constant name with `=` or `is`. A candidate number is a whole integer literal, with its `_` digit separators.

#### Scenario: Summary bound mismatch
- **WHEN** A spec scenario says `SUMMARY_MAX_CHARS` is 40, and the staged tree sets `SUMMARY_MAX_CHARS = 60`.
- **THEN** The check returns one problem that names `SUMMARY_MAX_CHARS`, 40 and 60.

#### Scenario: An assignment in a code span
- **WHEN** A design decision quotes `SUMMARY_MAX_CHARS: Final[int] = 40`, and the staged tree sets `SUMMARY_MAX_CHARS = 60`.
- **THEN** The check returns one problem that names `SUMMARY_MAX_CHARS`, 40 and 60.

#### Scenario: A literal with digit separators
- **WHEN** A feasibility line quotes `constants.py:195:CONST_AGENTS_MD_MAX_CHARS: Final[int] = 6_500`, and the staged tree sets `CONST_AGENTS_MD_MAX_CHARS: Final[int] = 6_500`.
- **THEN** The check returns no problem about `CONST_AGENTS_MD_MAX_CHARS`.

#### Scenario: A literal with digit separators that differs
- **WHEN** A feasibility line quotes `constants.py:195:CONST_AGENTS_MD_MAX_CHARS: Final[int] = 6_400`, and the staged tree sets `CONST_AGENTS_MD_MAX_CHARS: Final[int] = 6_500`.
- **THEN** The check returns one problem that names `CONST_AGENTS_MD_MAX_CHARS`, 6400 and 6500.

#### Scenario: Summary bound match
- **WHEN** A design decision says `SUMMARY_MAX_CHARS` is 60, and the staged tree sets `SUMMARY_MAX_CHARS = 60`.
- **THEN** The check returns no problem about `SUMMARY_MAX_CHARS`.

#### Scenario: A bound after the constant name
- **WHEN** A requirement says `SUMMARY_MAX_CHARS` holds 60 characters, and the staged tree sets `SUMMARY_MAX_CHARS = 60`.
- **THEN** The check returns no problem about `SUMMARY_MAX_CHARS`.

#### Scenario: A note reference beside the constant
- **WHEN** A requirement says `SUMMARY_MAX_CHARS` is 60 (#2714), and the staged tree sets `SUMMARY_MAX_CHARS = 60`.
- **THEN** The check returns no problem about `SUMMARY_MAX_CHARS`.

#### Scenario: Two numbers in one sentence
- **WHEN** A design decision says `SUMMARY_MAX_CHARS` is 40, while the staged tree sets it to 60.
- **THEN** The check returns no problem about `SUMMARY_MAX_CHARS`, because the sentence is ambiguous.

#### Scenario: A line range beside the constant
- **WHEN** A feasibility line says that `read_file` of `ci.py` lines 1790-2000 showed `ci.py:1830:if len(targets) <= DEFAULT_CI_TEST_SERIAL_MAX_FILES:`, and the staged tree sets `DEFAULT_CI_TEST_SERIAL_MAX_FILES = 12`.
- **THEN** The check returns no problem about `DEFAULT_CI_TEST_SERIAL_MAX_FILES`.

#### Scenario: A number that is no value of the constant
- **WHEN** A sentence holds `DEFAULT_CI_TEST_SERIAL_MAX_FILES + 1`, or runs pytest with `-n 0` and with `-n DEFAULT_CI_TEST_NARROWED_WORKERS`, or adds `DEFAULT_CI_TEST_SERIAL_MAX_TESTS: Final[int] = 50` after `DEFAULT_CI_TEST_NARROWED_WORKERS`, or edits line 266 that names `CONST_ROADMAP_IMPLEMENT_MAX_REFUSALS`, and the staged tree defines the named constant with another value.
- **THEN** The check returns no problem about the constant, because the sentence gives the number to no constant that the tree defines.

#### Scenario: A new value that the change sets
- **WHEN** A task says "Raise `SUMMARY_MAX_CHARS` to 80", or a test patches `SUMMARY_MAX_CHARS` to 1, and the staged tree sets `SUMMARY_MAX_CHARS = 60`.
- **THEN** The check returns no problem about `SUMMARY_MAX_CHARS`, because the staged tree is the commit before the change.

### Requirement: The prose scan ignores a constant that the staged tree does not define
The prose scan of constant claims MUST skip a constant name that the staged tree does not define as a module-level integer assignment.

#### Scenario: New plan constant
- **WHEN** A design decision names `PLAN_SUMMARY_MAX_CHARS = 47`, and the staged tree does not define `PLAN_SUMMARY_MAX_CHARS`.
- **THEN** The check returns no problem about `PLAN_SUMMARY_MAX_CHARS`.

#### Scenario: Non-literal assignment
- **WHEN** A staged module sets `SUMMARY_MAX_CHARS` from a call, and the plan gives it the value 40.
- **THEN** The check returns no problem about `SUMMARY_MAX_CHARS`.

#### Scenario: Ambiguous definition
- **WHEN** Two staged modules set `SUMMARY_MAX_CHARS` to different integers, and the plan gives it the value 40.
- **THEN** The check returns no problem about `SUMMARY_MAX_CHARS`, because the tree holds no one value.

### Requirement: The check reads constants without running staged code
The plan check MUST read the constant values with the Python `ast` module and MUST NOT import or execute a staged file.

#### Scenario: A staged module with a side effect
- **WHEN** A staged Python module writes a file at import, and the plan says `SUMMARY_MAX_CHARS` is 60.
- **THEN** The check writes no file and returns no problem about `SUMMARY_MAX_CHARS`.

#### Scenario: An alias to another constant
- **WHEN** A staged module sets `BODY_MAX_CHARS = CONST_ROADMAP_IMPLEMENT_BODY_MAX_CHARS` and another staged module sets `CONST_ROADMAP_IMPLEMENT_BODY_MAX_CHARS = 1000`, and the plan says `BODY_MAX_CHARS` is 1000.
- **THEN** The check returns no problem about `BODY_MAX_CHARS`.

### Requirement: The task commands carry no constant claim
The plan check MUST NOT compare a number in `tasks.md` with a constant.

#### Scenario: Task command number
- **WHEN** `tasks.md` holds `SUMMARY_MAX_CHARS` and 40 in one command, and the staged tree sets `SUMMARY_MAX_CHARS = 60`.
- **THEN** The check returns no problem about `SUMMARY_MAX_CHARS`.

### Requirement: The replay passes recorded constants
The stage eval replay MUST pass the constants of a case to the plan check and MUST read no git.

#### Scenario: Recorded constants
- **WHEN** A case records `SUMMARY_MAX_CHARS` as 60, and its spec scenario says 40.
- **THEN** The replay refuses the plan with the problem that names the constant, 40 and 60.

#### Scenario: A case with no constants
- **WHEN** A case records no constants.
- **THEN** The replay runs the check with an empty mapping and keeps the result it gives today.

### Requirement: The prompt asks for the staged value of a constant
The plan stage prompt SHALL list `constant_claims` among the reply keys and tell the model to cite the staged value of each constant that the plan relies on, with the constant name and its value, and to give no new name to the bound of a constant that the staged tree defines. It SHALL state that a claim names a constant that the staged tree defines, and that a constant the plan creates is no claim.

#### Scenario: Prompt rule
- **WHEN** The prompt rules test reads `src/devops_cli/ai/tasks/roadmap_stage_change.md`.
- **THEN** The text holds an instruction to cite the staged value of each constant that the plan relies on.

#### Scenario: Prompt claim rule
- **WHEN** The test reads the text of `src/devops_cli/ai/tasks/roadmap_stage_change.md`.
- **THEN** The text holds the sentence that a claim names a constant of the staged tree and that a constant the plan creates is no claim.

### Requirement: A read of a model attribute that the model lacks is refused
The stage proposal check SHALL refuse a plan that names an attribute that the Pydantic model of the staged commit does not define, and SHALL name the reference and the module of the model in the problem.

#### Scenario: PullStatus lacks labels
- **WHEN** A plan names `PullStatus.labels`, and the recorded `PullStatus` of `src/devops_cli/github/client.py` defines no `labels` field.
- **THEN** `check_proposal` returns a problem that names `PullStatus.labels` and `src/devops_cli/github/client.py`.

#### Scenario: A model field that exists passes
- **WHEN** A plan names `PullStatus.state`, and the recorded `PullStatus` of `src/devops_cli/github/client.py` defines `state`.
- **THEN** `check_proposal` returns no problem for that reference.

#### Scenario: A name that is no model class is left alone
- **WHEN** A plan names `stage_ready.item`, and no Pydantic model class of the staged commit is named `stage_ready`.
- **THEN** `check_proposal` returns no problem for that reference.

#### Scenario: A caller gives no model map
- **WHEN** `check_proposal` runs with no `models` argument on a plan that names `PullStatus.labels`.
- **THEN** `check_proposal` returns no problem for that reference.

### Requirement: The module of a model that a plan extends is in changes
The stage proposal check SHALL return a problem that names the module of a model when a plan reads an attribute that the model lacks and no group lists that module in `changes`, and SHALL return no such problem when a group lists it.

#### Scenario: The plan omits the model module
- **WHEN** A plan reads `PullStatus.labels` and no group lists `src/devops_cli/github/client.py` in `changes`.
- **THEN** `check_proposal` returns a problem that tells the model to add `src/devops_cli/github/client.py` to a group's `changes`.

#### Scenario: The plan lists the model module
- **WHEN** A plan reads `PullStatus.labels` and a group lists `src/devops_cli/github/client.py` in `changes`.
- **THEN** `check_proposal` returns no problem for the model attribute.

#### Scenario: A second reply with the same gap stops the item
- **WHEN** The first, the second and each later reply read `PullStatus.labels` and omit `src/devops_cli/github/client.py` from `changes`.
- **THEN** The stage job records a failure of the item with `RoadmapStageError`, and the plan holds no ready change.

### Requirement: Resolve cited command spans
The plan check SHALL resolve every `devops` command span in the Feasibility text and the task text against the real command tree, except a span that is the name of a spec requirement.

#### Scenario: Unknown subcommand is refused
- **WHEN** A plan cites `uv run devops ai ast-graph --help`.
- **THEN** The check returns a problem that names `ai ast-graph` and refuses the plan.

### Requirement: Accept a resolved command span
The plan check SHALL accept a `devops` command span that resolves to a leaf command with valid options.

#### Scenario: Known subcommand is accepted
- **WHEN** A plan cites `uv run devops ai ast graph --help`.
- **THEN** The check returns no command-resolution problem for that span.

### Requirement: Resolve cited option flags
The plan check SHALL resolve each option flag in a cited `devops` command span against that command.

#### Scenario: Unknown option is refused
- **WHEN** A plan cites `uv run devops gh pages verify --root_dir .`.
- **THEN** The check returns a problem that names `--root_dir` and refuses the plan.

#### Scenario: Known option is accepted
- **WHEN** A plan cites `uv run devops gh pages verify --dir .`.
- **THEN** The check returns no command-resolution problem for that span.

### Requirement: Resolve cited MCP exposure keys
The plan check SHALL resolve each quoted tuple key that a plan cites against `CONST_MCP_EXPOSURE_TABLE`. It SHALL read a quoted tuple as a cited key only when the sentence that holds the tuple names `CONST_MCP_EXPOSURE_TABLE` or the words "exposure table".

#### Scenario: Unknown MCP exposure key is refused
- **WHEN** A plan cites the exposure table key `("ai", "ast-graph")`.
- **THEN** The check returns a problem that names `("ai", "ast-graph")` and refuses the plan.

#### Scenario: Known MCP exposure key is accepted
- **WHEN** A plan cites the exposure table key `("ai", "ast", "graph")`.
- **THEN** The check returns no MCP exposure problem for that key.

#### Scenario: A quoted tuple of another table is no key
- **WHEN** A plan says that the fixture table of `tests/conftest.py` lists `("reset_logfire_bridge",)`.
- **THEN** The check returns no MCP exposure problem.

#### Scenario: The sentence of the tuple decides
- **WHEN** A plan names the exposure table in one sentence and quotes the tuple `("ai", "ast-graph")` in the next sentence.
- **THEN** The check returns no MCP exposure problem.

### Requirement: Gate refuses unsupported Job command
The staging gate SHALL refuse a plan that adds a command to the Job when its `## Feasibility` section names no runner capability for that command.

#### Scenario: Unsupported Job command is refused
- **WHEN** A plan adds `devops review` to the Job and its Feasibility section names no review tool from `NOT_IN_RUNNER`.
- **THEN** The gate returns a refusal that names `devops review` and the missing runner capability.

### Requirement: Gate refuses unsupported verify program
The staging gate SHALL refuse a plan whose task verify runs a `NOT_IN_RUNNER` program without a `## Feasibility` line that names its runner capability.

#### Scenario: Helm verify is refused
- **WHEN** A plan has a task verify that runs `helm template` and its Feasibility section names no runner capability for `helm`.
- **THEN** The gate returns a refusal that names `helm` and the missing runner capability.

### Requirement: Docker verify is refused
The staging gate SHALL refuse a medium-effort plan whose task verify runs `docker` without a `## Feasibility` line that names its runner capability.

#### Scenario: Medium-effort Docker verify is refused
- **WHEN** A medium-effort plan has a task verify that runs `docker build` and its Feasibility section names no runner capability for `docker`.
- **THEN** The gate returns a refusal that names `docker` and the missing runner capability.

### Requirement: The table builder parses only the modules that name the registry
The table builder SHALL read the text of each test module, and MUST NOT parse a module whose text does not hold `REGISTRY_COUNTS`. A module that holds the name only outside a module-level assignment, such as in a comment, SHALL give no entry.

#### Scenario: A module with no declaration is not parsed
- **WHEN** `counts_in` reads a test module whose text does not hold `REGISTRY_COUNTS`.
- **THEN** It returns no entry, and `ast.parse` gets no call for the text of that module.

#### Scenario: The name in a comment gives no entry
- **WHEN** `counts_in` reads a test module that holds `REGISTRY_COUNTS` only in a comment.
- **THEN** It returns no entry.

### Requirement: A command cited in a sentence ends at the first word that the command tree does not take
The plan check SHALL end a `devops` command that a sentence cites with no code span at the first word that the command tree does not take. The command tree takes an option, the values of a known option, a subcommand name and the declared arguments of the command. Each `uv run devops` of a sentence SHALL start a new command.

#### Scenario: Prose after a command is no argument
- **WHEN** a plan cites `uv run devops ci to confirm the full gate including the constructs row passes` in a sentence with no code span
- **THEN** the check returns no command-resolution problem

#### Scenario: An unknown option in a sentence is refused
- **WHEN** a plan cites `uv run devops gh pages verify --root_dir docs to check the pages` in a sentence with no code span
- **THEN** the check returns a problem that names `--root_dir`

#### Scenario: An unknown option after an argument in a sentence is refused
- **WHEN** a plan cites `uv run devops pr monitor 4982 --bogus to watch it` in a sentence with no code span
- **THEN** the check returns a problem that names `--bogus`

### Requirement: A command cited in a sentence keeps its subcommand and a word before an option
The plan check SHALL keep the next word of a sentence in a cited command when the group before it needs a subcommand. It SHALL keep a word before an option in the cited command, because a sentence puts no option after an English word.

#### Scenario: An unknown subcommand in a sentence is refused
- **WHEN** a plan cites `uv run devops roadmap bogus 3076 to see the job` in a sentence with no code span
- **THEN** the check returns a problem that names `bogus`

#### Scenario: An unknown subcommand before an option in a sentence is refused
- **WHEN** a plan cites `uv run devops ai ast-graph --help to see the options` in a sentence with no code span
- **THEN** the check returns a problem that names `ast-graph`

### Requirement: A class claim quotes the class source at the staged commit
`check_proposal` SHALL return the class-claim problem when a design decision, a rejected alternative or a `feasibility` line names an internal class under `src/` in a code span that starts with the class name and no other code span of that line holds text of that class at the staged commit.

#### Scenario: A decision that names a class with no quote is refused
- **WHEN** A decision names `StagedTree` in a code span and gives no other code span of that line
- **THEN** `check_proposal` returns the `stage_problem_class_claim` problem for that decision.

#### Scenario: A decision that names a class and quotes it passes
- **WHEN** A decision names `StagedTree.read` and another code span of the line holds `ls-files`
- **THEN** `check_proposal` returns no class-claim problem for that decision.

#### Scenario: A quote that the class does not hold is refused
- **WHEN** A `feasibility` line names `StagedTree` and quotes `file text` in a code span
- **THEN** `check_proposal` returns the class-claim problem for that line.

#### Scenario: A name that no class under src defines is no claim
- **WHEN** A rejected alternative names `ConfigDict` in a code span
- **THEN** `check_proposal` returns no class-claim problem for that alternative.

### Requirement: The class claim reads the class at the staged commit
The check SHALL read each class that a claim names from the staged commit with `git show`, SHALL compare a whitespace-squashed quote of at least three characters with the whitespace-squashed source of that class, and SHALL read the definition line of a class that declares no base.

#### Scenario: The comparison reads the staged commit
- **WHEN** The working tree holds a text that the class source at the staged commit lacks, and a decision quotes it
- **THEN** `check_proposal` returns the class-claim problem for that decision.

#### Scenario: A quote of fewer than three characters is refused
- **WHEN** A decision names `StagedTree` and quotes `ls` in a code span
- **THEN** `check_proposal` returns the class-claim problem for that decision.

#### Scenario: A class that declares no base is read
- **WHEN** A decision names `StagedTree`, which declares no base, and quotes `ls-files`
- **THEN** `check_proposal` returns no class-claim problem for that decision.

### Requirement: The class-claim problem names the class and the plan section
The class-claim problem SHALL come from a `RoadmapMessages` entry that names the class and the plan section, so the planner knows where to add the quote.

#### Scenario: The problem names the class and the section
- **WHEN** The rule refuses a decision that names `StagedTree`
- **THEN** The problem holds `StagedTree` and the word `decision`.

### Requirement: The replay judges a false class claim
The stage replay SHALL hold a case whose plan makes a false claim about an internal class, SHALL record that defect under the `paths` gate, and SHALL hold the note that the case reads no commit when it names no commit.

#### Scenario: The paths gate catches the false claim
- **WHEN** The replay runs the case whose decision claims that `StagedTree` holds file text
- **THEN** The `paths` gate problem holds `StagedTree` and the replay counts the defect as caught.

#### Scenario: The case that reads no commit says so
- **WHEN** The case of the false claim names no base commit and no merge commit
- **THEN** Its notes say that it reads no commit.

### Requirement: A member claim names a member that the class body defines
`check_proposal` SHALL return the member-claim problem when a design decision, a rejected alternative or a `feasibility` line names a class member in a code span and the class body at the staged commit defines no such member.

#### Scenario: A member the staged class lacks is refused
- **WHEN** A decision names `TaskGroup.kind` and quotes `class TaskGroup:`
- **THEN** `check_proposal` returns the member-claim problem for that decision.

#### Scenario: A member the staged class defines is accepted
- **WHEN** A decision names `TaskGroup.tasks` and quotes `tasks: tuple[GroupTask, ...]`
- **THEN** `check_proposal` returns no member-claim problem for that decision.

### Requirement: The member-claim problem names the class, the member and the plan section
The member-claim problem SHALL come from a `RoadmapMessages` entry that names the class, the member and the plan section, so the planner knows which member the class lacks.

#### Scenario: The problem names the class, the member and the section
- **WHEN** The rule refuses a decision that names `TaskGroup.kind`
- **THEN** The problem holds `TaskGroup`, `kind` and the word `decision`.

### Requirement: A cited command that omits a required option is refused
The plan check SHALL refuse a plan that cites a `devops` command line that gives a token after the command path and omits a required option of that command, and the problem SHALL name the option.

#### Scenario: The summary option is missing from a plan line
- **WHEN** a plan cites `devops pr describe 1` in its Feasibility text
- **THEN** the citation gate returns a problem that names `--summary`, and the plan check refuses the plan

### Requirement: The stage reply holds structured constant claims
`StageProposal` SHALL hold `constant_claims`, a list of `StageConstantClaim` entries that each give a constant `name` and an integer `value`, and the list MUST be empty when a reply omits it. `StageConstantClaim` MUST refuse a `name` that is not a Python identifier.

#### Scenario: A reply with one claim
- **WHEN** A reply gives `constant_claims` with the name `SUMMARY_MAX_CHARS` and the value 60.
- **THEN** The validated proposal holds one entry, and the entry keeps the name `SUMMARY_MAX_CHARS` and the value 60.

#### Scenario: A reply with no claim list
- **WHEN** A reply gives no `constant_claims`.
- **THEN** The validated proposal holds an empty `constant_claims` and no validation error.

#### Scenario: A name with a hyphen
- **WHEN** A reply gives the claim name `SUMMARY-MAX`.
- **THEN** Validation raises an error for `constant_claims`.

### Requirement: A structured claim matches the staged value
`check_proposal` SHALL refuse a claim whose value differs from the staged value of its name, and the message SHALL name the constant and the staged value. `check_proposal` SHALL refuse a claim whose name the staged values do not hold, and the message SHALL name the constant.

#### Scenario: A claim with the staged value
- **WHEN** The plan claims `SUMMARY_MAX_CHARS` with the value 60, and the staged value is 60.
- **THEN** No problem names `SUMMARY_MAX_CHARS`.

#### Scenario: A claim with another value
- **WHEN** The plan claims `SUMMARY_MAX_CHARS` with the value 40, and the staged value is 60.
- **THEN** One problem names `SUMMARY_MAX_CHARS` and the staged value 60.

#### Scenario: A claim the staged values do not hold
- **WHEN** The plan claims `PLAN_SUMMARY_MAX_CHARS` with the value 47, and the staged values hold no such name.
- **THEN** One problem names `PLAN_SUMMARY_MAX_CHARS`.

### Requirement: The prose scan runs only when the claim list is empty
`check_proposal` SHALL run the prose scan of constant claims only when `constant_claims` is empty.

#### Scenario: A reply with no claim list and a prose claim
- **WHEN** A reply gives no `constant_claims`, and a design decision quotes `SUMMARY_MAX_CHARS: Final[int] = 40` while the staged tree sets `SUMMARY_MAX_CHARS = 60`.
- **THEN** The check returns the prose problem for that sentence.

#### Scenario: A reply with a claim list and a prose claim
- **WHEN** A reply gives a claim for `SUMMARY_MAX_CHARS` and a sentence holds two numbers beside it.
- **THEN** The check returns no prose problem for that sentence.

### Requirement: A caller with no staged values judges no claim
`check_proposal` SHALL judge no constant claim when its caller gives no staged values.

#### Scenario: A caller with no staged values
- **WHEN** `check_proposal` runs with no `constants` argument on a plan whose claim list holds a claim for `SUMMARY_MAX_CHARS`.
- **THEN** No problem names `SUMMARY_MAX_CHARS`.

### Requirement: The stage job reads the value of each claimed name
The stage job SHALL read the staged value of each name in `constant_claims` and pass it to `check_proposal`.

#### Scenario: A claim of a name no plan text cites
- **WHEN** A reply claims `SUMMARY_MAX_CHARS` and no plan text names the constant.
- **THEN** The job reads the staged value 60 for the claim.

### Requirement: A code span that is a requirement name is no command
The plan check SHALL find no command in a code span that equals the name of a requirement of a base spec or of the spec delta of the plan. A span that adds a word or an option to such a name SHALL stay a command.

#### Scenario: The name of a base requirement
- **WHEN** A plan cites the span `devops pr describe prints the title and the body`, and a base spec holds a requirement with that name.
- **THEN** The check returns no command-resolution problem for that span.

#### Scenario: The name of a requirement of the delta
- **WHEN** A task names the span `devops pr describe has a JSON format`, and the delta of the plan adds a requirement with that name.
- **THEN** The check returns no command-resolution problem for that span.

#### Scenario: A name with one more option
- **WHEN** A plan cites `devops pr describe has a JSON format --bogus`, and a base spec holds only the name before the option.
- **THEN** The check returns a problem for that span.

### Requirement: A command between two backticks ends at the second backtick
The plan check SHALL end a command that a sentence cites between two backticks at the second backtick, and SHALL resolve all of its words as the words of a code span.

#### Scenario: A quoted source line holds a command
- **WHEN** A plan quotes a source line between backticks, and the line holds `uv run devops docs generate` between backticks of its own.
- **THEN** The check returns no command-resolution problem.

#### Scenario: A quoted source line holds a wrong command
- **WHEN** The command of the quoted line is `uv run devops docs bogus`.
- **THEN** The check returns a problem that names `bogus`.
