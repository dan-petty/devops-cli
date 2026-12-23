# roadmap-refine/context Specification

## Purpose
The context that the stage and refine jobs give the model about cited code: the tests and the callers of a cited symbol, and the requirement names of the specs that cover a cited file.

## Requirements

### Requirement: The context lists the tests and the callers of a cited symbol
The context that the stage and refine jobs give the model SHALL hold, for up to five identifiers that the item cites in backticks, the source files of the checked-out commit that name each one as a whole word, Markdown files excepted. It SHALL name the file and line of up to three definitions, then the test files, then the callers. A test file is under `tests/` or named `test_*.py` or `*_test.py`; every other file is a caller. An identifier that no file names SHALL add no section.

#### Scenario: A cited symbol is named by tests and by source files
- **WHEN** an item cites `hello_world`, and `tests/test_sample.py`, `pkg/test_inline.py` and `pkg/inline_test.py` name it, and `src/caller.py`, `src/contest.py` and `src/sample.py` name it
- **THEN** the context holds the section "Tests and callers of `hello_world`", the three test files under "Tests:" and the three source files under "Callers:"

#### Scenario: A cited Rust function
- **WHEN** an item cites `explorer_patrol_system`, which `src/game/unit.rs` defines on line 5 and calls, and `tests/patrol.rs` calls it
- **THEN** the section of `explorer_patrol_system` holds "Defined at: src/game/unit.rs:5", `tests/patrol.rs` under "Tests:" and `src/game/unit.rs` under "Callers:"

#### Scenario: A cited symbol that no file names
- **WHEN** an item cites `missing_symbol` and no source file names it
- **THEN** the context holds no section "Tests and callers"

### Requirement: The paths of one symbol are bounded
The context SHALL list at most `CONST_ROADMAP_REFINE_MAX_PATHS_PER_SYMBOL` paths for one cited identifier, 50 paths, and SHALL list the tests before the callers when the list is cut. When it cuts the list, the context SHALL say how many paths it shows, how many files name the identifier, and how many it leaves out.

#### Scenario: More files name a symbol than the bound
- **WHEN** the bound is 3, and five test files and one source file name the cited identifier `hello_world`
- **THEN** the section of `hello_world` lists three test files and no caller, and ends with the line "(3 of 6 paths shown; 3 more left out)"

### Requirement: The context names the requirements of the specs that cover a cited file
The context SHALL hold the names of the `### Requirement:` headings of each base spec in `openspec/specs/` that covers a cited file, in the order of the spec, for up to five specs and up to 40 names each. A spec covers a module of `src/devops_cli` when its name is the package and the module joined with hyphens, or the start of that name up to a hyphen. A spec also covers a file when its text names the path of the file. A spec that covers no cited file SHALL add no section.

#### Scenario: A cited module has a spec of its name
- **WHEN** an item cites `src/devops_cli/widget/render.py`, and `openspec/specs/widget-render/spec.md` holds two requirements, and `openspec/specs/widget/spec.md` holds one, and `openspec/specs/other/spec.md` holds one
- **THEN** the context holds the section "Requirements of widget-render" with both names, and the section "Requirements of widget" with its name, and no name from `other`

#### Scenario: A spec names the path of a cited file
- **WHEN** an item cites `src/devops_cli/widget/render.py`, and the text of `openspec/specs/named-by-path/spec.md` names that path
- **THEN** the context holds the section "Requirements of named-by-path" with the requirement names of that spec

#### Scenario: No spec covers the cited file
- **WHEN** an item cites `src/sample.py` and no spec covers it
- **THEN** the context holds no section "Requirements of"

### Requirement: The new sections come before the cited code and stay inside the budget
The context SHALL put the sections of tests and callers and of requirement names before the cited code, so the cut of the token budget, which takes the end first, keeps them. The whole context SHALL stay inside the token budget that the job gives it.

#### Scenario: The sections come before the code
- **WHEN** an item cites `src/devops_cli/widget/render.py` and the spec `widget-render` covers it
- **THEN** the section "Requirements of widget-render" is before the section "Code: src/devops_cli/widget/render.py"

#### Scenario: A small budget
- **WHEN** forty test files name a cited identifier and the budget is 120 tokens
- **THEN** the context holds at most 120 tokens

### Requirement: The context reads a nested capability
The context SHALL take each `spec.md` at any depth under `openspec/specs/` as the capability of its folder path. A nested capability `<area>/<name>` SHALL cover a module when its area covers that module by name, and SHALL cover a file when its text names the path of the file.

#### Scenario: A cited module has a nested capability of its name
- **WHEN** an item cites `src/devops_cli/widget/render.py`, and `openspec/specs/widget-render/output/spec.md` holds one requirement, and `openspec/specs/other/nested/spec.md` holds one
- **THEN** the context holds the section "Requirements of widget-render/output" with its name, and no name from `other/nested`

#### Scenario: A nested capability names the path of a cited file
- **WHEN** an item cites `src/devops_cli/widget/render.py`, and the text of `openspec/specs/named/by-path/spec.md` names that path
- **THEN** the context holds the section "Requirements of named/by-path" with its name

### Requirement: A slow identifier grep does not halt context collection
The context collection for cited identifiers in refine SHALL exclude archive and test fixture paths (`openspec/changes/archive`, `tests/fixtures`) and bound matches per file with `--max-count=5`. A git grep command that times out SHALL yield no matches for that identifier and SHALL NOT halt context collection or raise an unhandled exception.

#### Scenario: Git grep times out for a cited identifier
- **WHEN** an item cites an identifier whose git grep times out after 15 seconds
- **THEN** refine logs a warning, excludes matches for that identifier, and continues context collection with other cited context

### Requirement: The refine proposal context is capped by a job constant
The refine job SHALL cap the token budget of the repository context for proposal generation to `CONST_ROADMAP_REFINE_CONTEXT_MAX_TOKENS`, 20,480 tokens, or the model context window divided by 2, whichever is smaller.

#### Scenario: Proposal context with a large model window
- **WHEN** the context window of the task `refine` is 256,000 and cited context exceeds 20,480 tokens
- **THEN** the proposal context holds at most 20,480 tokens

### Requirement: The refine context holds the AGENTS.md of the item's commit
The refine context SHALL hold the `AGENTS.md` of the item's `sha` under its own heading, before the `CONTEXT.md` section and the ADR sections, cut to `CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS` tokens.

#### Scenario: A commit with an AGENTS.md
- **WHEN** the context is built for a commit whose AGENTS.md holds a known first rule line
- **THEN** the context holds that line under the rules heading

#### Scenario: The rules section comes first
- **WHEN** the commit holds an AGENTS.md and a CONTEXT.md
- **THEN** the rules heading comes before the CONTEXT.md heading

#### Scenario: A 44,535-character AGENTS.md
- **WHEN** the AGENTS.md at the item's sha holds 44,535 characters
- **THEN** the rules section holds at most the cap and ends with the mark of a cut

### Requirement: The rules section comes from the item's commit and not the working tree
The refine context SHALL read the `AGENTS.md` at the item's `sha` and SHALL NOT read the `AGENTS.md` of the working tree.

#### Scenario: The working tree differs from the commit
- **WHEN** the AGENTS.md at the sha holds one rule line and the working-tree AGENTS.md holds another
- **THEN** the context holds the line of the sha and not the working-tree line

### Requirement: The refine context gets the generic rules when the commit holds none
The refine context SHALL hold one section of the generic kit rules, under a heading that states that they are generic, when the item's commit holds no `AGENTS.md`.

#### Scenario: A commit with no AGENTS.md
- **WHEN** the item's commit holds no AGENTS.md and the working tree holds one
- **THEN** the context holds one rules section whose heading states that the rules are generic

### Requirement: The refine context holds a one-line index of ADRs in force
`collect_context` SHALL list each ADR in force at the staged commit as `ADR NNNN: <title>` in number order under one heading instructing `read_file` on `docs/adr/`, omitting superseded text, and SHALL omit the heading when none is in force.

#### Scenario: Superseded and accepted ADRs in one commit
- **WHEN** the commit holds accepted and superseded ADRs under `docs/adr/`
- **THEN** the context lists only ADRs in force under one heading naming `read_file` and `docs/adr`, with no full ADR body text

### Requirement: One blob reader for a refine item

A refine item SHALL use one blob reader for its context collection, its source check and its other repository file reads, so each different file at the item's sha costs at most one `git cat-file --batch` process for the item. The context collection SHALL read the cited files through that reader, so the source check starts no new `git cat-file` process for a cited file that the context collection read.

#### Scenario: Context and source check share one reader

- **WHEN** a test runs one refine item over a fake git whose commit holds three ADRs, one spec and two cited files, and records each git process
- **THEN** the fake git records at most one `cat-file --batch` process for each different file, and the source check starts no new `cat-file` process for the two cited files

### Requirement: The context reads the ADR files in one batch

The context collection SHALL read the ADR files of the item's sha in one `git cat-file --batch` process that holds one spec for each ADR path, and SHALL start no `git cat-file -t` or `git show` process.

#### Scenario: Three ADRs in one context read

- **WHEN** a test runs the context collection over a fake git whose commit holds three ADRs in force and a body that cites one file
- **THEN** the fake git records one `cat-file --batch` process whose standard input holds the three ADR paths, and it records no `cat-file -t` or `show` process
